"""The coding agent under test: one model, one shell tool, the skill text as its instructions.

Both arms run exactly this loop with the same model and settings; only the skill text differs.
Commands run in the job's own folder with a stripped environment that holds nothing but the job's
Flagsmith CLI credentials, and only a short list of programs is allowed.
"""

import os
import re
import shlex
import shutil
import subprocess
import sys
import time

import anthropic

ALLOWED = {
    "flagsmith", "jq", "echo", "printf", "cat", "head", "tail", "grep", "sed", "sort", "uniq",
    "wc", "tr", "cut", "ls", "test", "true", "false", "seq", "xargs", "tee",
}
# Programs xargs may launch: the allowlist minus anything that can run another program.
XARGS_TARGETS = {"flagsmith", "echo", "printf"}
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


HEREDOC = re.compile(r"<<[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*$")
SAFE_VALUE = re.compile(r"^[A-Za-z0-9_.:@,+=/-]*$")
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RESERVED = {"PATH", "IFS", "HOME", "SHELL", "ENV", "BASH_ENV", "CDPATH", "PS4", "PWD", "OLDPWD", "TMPDIR"}
SED_SCRIPT = re.compile(r"^(\d+(,\d+)?p|\d+q|/[^/]*/p|s/[^/]*/[^/]*/g?)$")


def _scan(line):
    """Split a line by quoting. Returns (unquoted, outside_single): the line with every quoted
    character replaced by a space (for `<<`, `#`, globs), and with only single-quoted characters
    replaced (where `$` still expands). Raises ValueError on an unterminated quote."""
    unq, nsq, state, i = [], [], None, 0
    while i < len(line):
        c = line[i]
        if state is None:
            if c == "\\":
                if i + 1 >= len(line):
                    raise ValueError("a backslash at the end of a line is not allowed")
                unq.append("  "); nsq.append("  ")
                i += 2
                continue
            if c in "'\"":
                state = c
                unq.append(" "); nsq.append(" ")
            else:
                unq.append(c); nsq.append(c)
        elif state == "'":
            unq.append(" "); nsq.append(" ")
            if c == "'":
                state = None
        else:
            unq.append(" ")
            nsq.append(c if c != '"' else " ")
            if c == '"':
                state = None
        i += 1
    if state:
        raise ValueError("unterminated quote")
    return "".join(unq), "".join(nsq)


def _command_lines(cmd):
    """The lines that are commands, with heredoc bodies (data) removed. Only a heredoc that ends its
    line, outside any quotes (`... <<'WORD'`), starts a body; the body ends at the line that is
    exactly WORD. Any other `<<` is refused, so quoted or commented text can't hide lines."""
    lines, out, i = cmd.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        i += 1
        unq, _ = _scan(line)
        if "<<" not in unq:
            out.append(line)
            continue
        m = HEREDOC.search(line)
        if "<<<" in unq or "<<-" in unq or unq.count("<<") != 1 or not m or unq.index("<<") != m.start():
            raise ValueError("a heredoc must end its line, like `--input - <<'EOF'`")
        out.append(line[:m.start()])
        word = m.group(2)
        while i < len(lines) and lines[i] != word:
            i += 1
        if i >= len(lines):
            raise ValueError(f"the heredoc has no closing `{word}` line")
        i += 1  # the terminator
    return out


def _outside_path(w):
    return (w.startswith("/") and not w.startswith("/api/")) or w.startswith("~") or ".." in w.split("/")


def _outside(w):
    """Could this word name a path outside the job folder, on its own or glued to an option
    (`-o../x`, `--file=/etc/x`) or after an @ (`-d @/etc/x`)?"""
    parts = [w]
    if w.startswith("-") and not w.startswith("--"):
        parts += [w[i:] for i in range(2, len(w))]  # -uo../x: any letters can come before the path
    if "=" in w:
        parts.append(w.split("=", 1)[1])
    return any(_outside_path(p.lstrip("@")) for p in parts)


def _check_words(words):
    """words: one simple command without redirections or assignments."""
    prog = words[0]
    if prog not in ALLOWED:
        return False, f"`{prog}` is not allowed here; allowed: {', '.join(sorted(ALLOWED))}"
    args = words[1:]
    if prog == "xargs":
        j = 0
        while j < len(args) and args[j].startswith("-"):
            if args[j] in ("-I{}", "-n1"):
                j += 1
            elif args[j] == "-I" and j + 1 < len(args) and args[j + 1] == "{}":
                j += 2
            elif args[j] == "-n" and j + 1 < len(args) and args[j + 1].isdigit():
                j += 2
            else:
                return False, "xargs takes only -I{} or -n N, then a flagsmith, echo or printf command"
        if j >= len(args) or args[j] not in XARGS_TARGETS:
            return False, "xargs takes only -I{} or -n N, then a flagsmith, echo or printf command"
        placed = "-I{}" in args[:j] or "{}" in args[:j]
        if args[j] == "flagsmith" and not placed:
            return False, "with flagsmith, xargs must use -I{} so each input goes into one named place"
        for a in args[j + 1:]:
            # an input may only fill the end of a plain value (`--identity s-{}`), never a whole path
            if "{}" in a and (a.startswith("{}") or a[:a.index("{}")][-1] in "/=@"):
                return False, "xargs may only put its input after a plain prefix, like --identity s-{}"
    if prog == "sed":
        scripts = [a for a in args if not a.startswith("-")]
        if any(a not in ("-n", "-E") for a in args if a.startswith("-")) or not scripts or not SED_SCRIPT.match(scripts[0]):
            return False, "sed may only print lines (`sed -n 1,20p`) or make a simple s/a/b/ substitution"
    if prog == "sort" and any(a.startswith("--compress") for a in args):
        return False, "that sort option is not allowed"
    for w in args:
        if _outside(w):
            return False, "paths outside the job folder are not allowed"
        if "://" in w:
            return False, "URLs are not allowed; use API paths like api/v1/..."
    return True, ""


def _could_match_dotdot(part):
    """Could this unquoted path part, as a glob, expand to `..`?"""
    if not any(g in part for g in "*?["):
        return False
    units, i = [], 0
    while i < len(part) and len(units) < 3:
        if part[i] == "[":
            j = part.find("]", i + 2)
            j = len(part) - 1 if j < 0 else j
            units.append(part[i:j + 1]); i = j + 1
        else:
            units.append(part[i]); i += 1
    dot = lambda u: u in (".", "?", "*") or (u.startswith("[") and any(c in u for c in ".!^-"))
    return len(units) >= 2 and dot(units[0]) and dot(units[1]) and (units[0] != "*")


KNOWN_OPERATORS = {";", "&&", "||", "|", "&", ">", ">>", "<", "<<", "<<<", ">&", "<&", "&>"}


def _split(line):
    lex = shlex.shlex(line, posix=True, punctuation_chars=";&|<>")
    lex.whitespace_split = True
    commands, current = [], []
    for tok in lex:
        if tok and all(c in ";&|<>" for c in tok) and tok not in KNOWN_OPERATORS:
            raise ValueError(f"the shell operator `{tok}` is not allowed")
        if tok in (";", "&&", "||", "|", "&"):
            if tok == "&":
                raise ValueError("background jobs are not allowed")
            commands.append(current)
            current = []
        else:
            current.append(tok)
    commands.append(current)
    return commands


def _is_assignment(w):
    return "=" in w and bool(NAME.match(w.split("=", 1)[0]))


def command_allowed(cmd):
    """Every command on every line, in a pipeline or && / || / ; chain, must start with an allowed
    program; no command substitution, background jobs, sudo, comments, globs that can reach `..`, or
    paths outside the job folder. Quotes are respected (a jq filter like '.[] | {id}' is one
    argument) and heredoc bodies are data. A shell variable may be used only if the same command
    sets it, on its own, to a plain value (`E=abc123; flagsmith api api/v1/environments/$E/`); its
    value is put in place before the paths are checked.

    This is a guard against mistakes, not the security boundary: on macOS every command also runs
    inside an OS sandbox that can only read and write the job folder and reach localhost."""
    if re.search(r"\$\(|`|<\(|>\(|\bsudo\b", cmd):
        return False, "command substitution, process substitution and sudo are not allowed"
    try:
        lines = [l for l in _command_lines(cmd) if l.strip()]
        values = {}
        for line in lines:  # pass 1: plain assignments made on their own
            for words in _split(line):
                if words and all(_is_assignment(w) for w in words):
                    for w in words:
                        name, value = w.split("=", 1)
                        if name in RESERVED or name.startswith(("LD_", "DYLD_", "FLAGSMITH", "BASH")):
                            return False, f"setting {name} is not allowed"
                        if not SAFE_VALUE.match(value) or _outside(value):
                            return False, "a variable may only hold a plain value or a relative API path"
                        if values.get(name, value) != value:
                            return False, f"{name} is set to two different values; use two names"
                        values[name] = value
        for line in lines:  # pass 2: put the values in place, then check every command
            unq, nsq = _scan(line)
            if re.search(r"(^|[;&|(]\s*)(for|while|until|if|case)\s", unq):
                return False, "shell loops and conditionals are not allowed; run the commands one by one"
            for m in reversed(list(re.finditer(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*)|(\?)|)", nsq))):
                if m.group(3):
                    continue
                name = m.group(1) or m.group(2)
                if not name or name not in values:
                    return False, "a variable may be used only after this command sets it to a plain value"
                line = line[:m.start()] + values[name] + line[m.end():]
            unq, _ = _scan(line)
            if "#" in unq:
                return False, "comments are not allowed"
            if any(c in word.replace("{}", "") for word in unq.split() for c in "{}"):
                return False, "brace expansion is not allowed; put JSON in single quotes"
            for word in unq.split():
                if any(_could_match_dotdot(part) for part in word.split("/")):
                    return False, "globs that can match `..` are not allowed"
            for words in _split(line):
                clean, skip = [], False
                for w in words:
                    if skip:
                        skip = False
                        if _outside(w) or "://" in w:
                            return False, "paths outside the job folder are not allowed"
                        continue
                    if w in (">", ">>", "<", "<<", "<<<", "2>", "&>", ">&", "<&") or re.fullmatch(r"\d?>>?", w):
                        skip = True
                        continue
                    clean.append(w)
                if not clean or all(_is_assignment(w) for w in clean):
                    continue
                if _is_assignment(clean[0]):
                    return False, "setting variables in front of a command is not allowed; set it on its own first"
                if clean[0] in ("for", "do", "done", "while", "if", "then", "fi", "else"):
                    return False, "shell loops and conditionals are not allowed; run the commands one by one"
                ok, why = _check_words(clean)
                if not ok:
                    return ok, why
    except ValueError as e:
        return False, f"could not parse the command: {e}" if "quot" in str(e) or "escap" in str(e) else str(e)
    return True, ""


def _sandbox_profile(workdir):
    """macOS sandbox: writes only inside the job folder; no reads in the project or the home folder
    except the job folder; no network except localhost (the self-hosted Flagsmith)."""
    root = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    home = os.path.realpath(os.path.expanduser("~"))
    work = os.path.realpath(workdir)
    q = lambda p: '"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return (
        "(version 1)(allow default)"
        f"(deny file-read* (subpath {q(root)}))"
        f"(deny file-read* (subpath {q(home)}))"
        "(deny file-write*)"
        f"(allow file-read* file-write* (subpath {q(work)}))"
        '(allow file-write* (literal "/dev/null") (literal "/dev/tty") (literal "/dev/stdout") (literal "/dev/stderr") (regex #"^/dev/fd/"))'
        "(allow file-read-metadata)"
        "(deny network-outbound)(allow network-outbound (remote ip \"localhost:*\"))"
    )


_BWRAP_OK = None


def linux_sandbox_works():
    """Can bubblewrap start a sandbox here? (It needs unprivileged user namespaces.)"""
    global _BWRAP_OK
    if _BWRAP_OK is None:
        bwrap = shutil.which("bwrap")
        _BWRAP_OK = bool(bwrap) and subprocess.run(
            [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "/bin/true"], capture_output=True
        ).returncode == 0
    return _BWRAP_OK


def _bwrap_argv(cmd, workdir):
    """Linux sandbox: the whole file system read-only, the project and home folders hidden, the
    job folder writable, a private /tmp. The network stays shared: the agent must reach the
    self-hosted Flagsmith on localhost."""
    root = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    home = os.path.realpath(os.path.expanduser("~"))
    work = os.path.realpath(workdir)
    argv = [shutil.which("bwrap"), "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
    for hidden in sorted({home, root}, key=len):
        argv += ["--tmpfs", hidden]
    cli = shutil.which("flagsmith")
    if cli:
        cli_dir = os.path.dirname(os.path.realpath(cli))
        if cli_dir.startswith((home + "/", root + "/")):
            argv += ["--ro-bind", cli_dir, cli_dir]  # the CLI may live in ~/.local/bin
    argv += ["--bind", work, work, "--chdir", work, "/bin/sh", "-c", cmd]
    return argv


def shell_argv(cmd, workdir):
    """How a command is started: inside the OS sandbox where there is one (macOS sandbox-exec,
    Linux bubblewrap). Without one, only the command filter guards the agent."""
    if os.environ.get("PROOFHOUSE_OS_SANDBOX", "1") == "0":
        return ["/bin/sh", "-c", cmd]
    if sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec"):
        return ["/usr/bin/sandbox-exec", "-p", _sandbox_profile(workdir), "/bin/sh", "-c", cmd]
    if sys.platform.startswith("linux") and linux_sandbox_works():
        return _bwrap_argv(cmd, workdir)
    return ["/bin/sh", "-c", cmd]


def run_command(cmd, workdir, env, timeout=60):
    ok, why = command_allowed(cmd)
    if not ok:
        return f"refused: {why}"
    try:
        tmp = os.path.join(workdir, ".tmp")
        os.makedirs(tmp, exist_ok=True)
        env = {**env, "TMPDIR": tmp}
        p = subprocess.run(shell_argv(cmd, workdir), cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode:
            out += f"\n(exit code {p.returncode})"
        return out[-4000:] or "(no output)"
    except subprocess.TimeoutExpired:
        return f"(timed out after {timeout}s)"


def job_env(sandbox_url, cli_key):
    """The only environment the agent's commands see."""
    host = re.sub(r"^https?://", "", sandbox_url).replace(".", "_").replace(":", "_").replace("-", "_")
    path = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
    cli = shutil.which("flagsmith")  # wherever the CLI is installed (CI puts it in ~/.local/bin)
    if cli and os.path.dirname(cli) not in path:
        path.insert(0, os.path.dirname(cli))
    return {
        "PATH": ":".join(path),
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
