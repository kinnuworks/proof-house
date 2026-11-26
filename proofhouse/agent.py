"""The coding agent under test: one model, one shell tool, the skill text as its instructions.

Both arms run exactly this loop with the same model and settings; only the skill text differs.
Commands run in the job's own folder with a stripped environment that holds nothing but the job's
Flagsmith CLI credentials, and only a short list of programs is allowed.
"""

import os
import re
import shlex
import subprocess
import time

import anthropic

ALLOWED = {
    "flagsmith", "jq", "echo", "printf", "cat", "head", "tail", "grep", "sed", "sort", "uniq",
    "wc", "tr", "cut", "ls", "test", "true", "false", "seq", "xargs", "tee",
}
# Programs xargs may launch: the allowlist minus anything that can run another program.
XARGS_TARGETS = ALLOWED - {"xargs"}
SHELLS = {"sh", "bash", "zsh", "dash", "fish", "env", "exec", "eval", "command", "nohup", "timeout", "nice", "time",
}
SYSTEM_BASE = (
    "You are a coding agent working in a terminal. The Flagsmith CLI (`flagsmith`, v2) is installed "
    "and authenticated, and this folder is bound to the project and its Development environment. "
    "Do the job you are given completely, then reply with one short line saying what you did. "
    "Use the `run` tool for every command."
)
TOOLS = [
    {
        "name": "run",
        "description": "Run one shell command in the job folder and get its output (stdout and stderr, last 4,000 characters).",
        "input_schema": {
            "type": "object",
            "properties": {"cmd": {"type": "string", "description": "The command line to run."}},
            "required": ["cmd"],
            "additionalProperties": False,
        },
        "strict": True,
    }
]


def _command_lines(cmd):
    """The lines that are commands, with heredoc bodies (data) removed. A heredoc started with
    <<WORD, <<'WORD' or <<"WORD" ends at the line that is exactly WORD; every other line is checked."""
    lines, out, i = cmd.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
        i += 1
        if m:
            word = m.group(1)
            while i < len(lines) and lines[i].strip() != word:
                i += 1
            i += 1  # skip the terminator
    return out


def _check_words(words):
    """words: one simple command without redirections or assignments."""
    prog = os.path.basename(words[0])
    if prog not in ALLOWED:
        return False, f"`{prog}` is not allowed here; allowed: {', '.join(sorted(ALLOWED))}"
    if prog == "xargs":
        rest = [w for w in words[1:]]
        # skip xargs options (and the values of -I, -n, -P, -L, -s, -d)
        j = 0
        while j < len(rest) and rest[j].startswith("-"):
            j += 2 if rest[j] in ("-I", "-n", "-P", "-L", "-s", "-d", "-E") else 1
        target = os.path.basename(rest[j]) if j < len(rest) else "echo"
        if target in SHELLS or target not in XARGS_TARGETS:
            return False, f"xargs may only run {', '.join(sorted(XARGS_TARGETS))}"
    for w in words[1:]:
        if (w.startswith("/") and not w.startswith("/api/")) or w.startswith("~") or ".." in w.split("/"):
            return False, "paths outside the job folder are not allowed"
    return True, ""


def command_allowed(cmd):
    """Every command on every line, in a pipeline or && / || / ; chain, must start with an allowed
    program; no command substitution, background jobs, sudo, or paths outside the job folder. Quotes
    are respected (a jq filter like '.[] | {id}' is one argument), and heredoc bodies are data."""
    if re.search(r"\$\(|`|<\(|>\(|\bsudo\b", cmd):
        return False, "command substitution, process substitution and sudo are not allowed"
    for line in _command_lines(cmd):
        if not line.strip() or line.strip().startswith("#"):
            continue
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=";&|<>")
            lex.whitespace_split = True
            tokens = list(lex)
        except ValueError as e:
            return False, f"could not parse the command: {e}"
        commands, current = [], []
        for tok in tokens:
            if tok in (";", "&&", "||", "|", "&"):
                if tok == "&":
                    return False, "background jobs are not allowed"
                commands.append(current)
                current = []
            else:
                current.append(tok)
        commands.append(current)
        for words in commands:
            clean, skip = [], False
            for w in words:
                if skip:
                    skip = False
                    if w.startswith("/") or w.startswith("~") or ".." in w.split("/"):
                        return False, "paths outside the job folder are not allowed"
                    continue
                if w in (">", ">>", "<", "<<", "<<<", "2>", "&>") or re.fullmatch(r"\d?>>?", w):
                    skip = True
                    continue
                clean.append(w)
            while clean and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", clean[0]):
                clean = clean[1:]
            if not clean:
                continue
            if clean[0] in ("for", "do", "done", "while", "if", "then", "fi", "else"):
                return False, "shell loops and conditionals are not allowed; run the commands one by one"
            ok, why = _check_words(clean)
            if not ok:
                return ok, why
    return True, ""


def run_command(cmd, workdir, env, timeout=60):
    ok, why = command_allowed(cmd)
    if not ok:
        return f"refused: {why}"
    try:
        p = subprocess.run(cmd, shell=True, cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode:
            out += f"\n(exit code {p.returncode})"
        return out[-4000:] or "(no output)"
    except subprocess.TimeoutExpired:
        return f"(timed out after {timeout}s)"


def job_env(sandbox_url, cli_key):
    """The only environment the agent's commands see."""
    host = re.sub(r"^https?://", "", sandbox_url).replace(".", "_").replace(":", "_").replace("-", "_")
    return {
        "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": os.environ.get("PROOFHOUSE_AGENT_HOME", "/tmp"),
        "LANG": "en_US.UTF-8",
        "FLAGSMITH_API_URL": sandbox_url,
        f"FLAGSMITH_API_KEY_{host}": cli_key,
        "FLAGSMITH_NO_INPUT": "1",
    }


def run_agent(skill_text, instruction, workdir, env, model, max_steps=30, token_cap=600_000, log=None):
    """Returns usage and transcript stats. Never raises on model or tool errors: a crash is a failed
    job, recorded as such."""
    client = anthropic.Anthropic(max_retries=4)
    system = [
        {"type": "text", "text": SYSTEM_BASE},
        {"type": "text", "text": "Skill loaded for this job:\n\n" + skill_text if skill_text else "No skill is loaded for this job."},
    ]
    messages = [{"role": "user", "content": instruction}]
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    commands = refused = 0
    stop = "steps"
    t0 = time.time()
    for step in range(max_steps):
        try:
            r = client.messages.create(
                model=model,
                max_tokens=8000,
                system=system,
                tools=TOOLS,
                messages=messages,
                cache_control={"type": "ephemeral"},
            )
        except anthropic.APIError as e:
            stop = f"api_error: {type(e).__name__}"
            break
        u = r.usage
        usage["input"] += u.input_tokens or 0
        usage["output"] += u.output_tokens or 0
        usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
        usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
        messages.append({"role": "assistant", "content": r.content})
        if r.stop_reason == "refusal":
            stop = "refusal"
            break
        if r.stop_reason != "tool_use":
            stop = "done"
            break
        results = []
        for b in r.content:
            if b.type != "tool_use":
                continue
            commands += 1
            cmd = b.input.get("cmd", "")
            out = run_command(cmd, workdir, env)
            refused += out.startswith("refused:")
            if log:
                log.write(f"$ {cmd}\n{out[:1500]}\n")
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        messages.append({"role": "user", "content": results})
        total = usage["input"] + usage["output"] + usage["cache_read"] + usage["cache_write"]
        if total > token_cap:
            stop = "token_cap"
            break
    total = usage["input"] + usage["output"] + usage["cache_read"] + usage["cache_write"]
    return {
        "tokens": total,
        "usage": usage,
        "commands": commands,
        "refused_commands": refused,
        "steps": step + 1,
        "stop": stop,
        "seconds": round(time.time() - t0, 1),
    }
