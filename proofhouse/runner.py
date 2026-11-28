"""Runs agent jobs and reports each one to Flagsmith Experimentation.

For every run:
1. Flagsmith Cloud decides which skill this run gets: `get_experiment_flag(flag, identifier=run_id)`
   returns the skill text and records the exposure (in build mode a local skill file is used and
   nothing is reported).
2. A fresh sandbox organisation and project is made for the job and seeded.
3. The agent does the job with the skill it was given.
4. The grader checks the sandbox's real state.
5. The outcome goes back to Flagsmith as events on the same identity: `job_done` when the job
   passed every check, `tokens` with the run's token count, `prod_write` when Production changed.
6. One ledger line per run is written locally, so Flagsmith's counts can be checked against ours.
"""

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

from . import grade, sandbox
from .agent import job_env, run_agent
from .fs import read_env_file

RUNS_DIR = "runs"


DEFAULT_MODEL = "claude-sonnet-5-5"  # the model of the pre-registered main run


def default_model():
    """PROOFHOUSE_MODEL, or the main run's model when it's unset or blank."""
    return os.environ.get("PROOFHOUSE_MODEL") or DEFAULT_MODEL


def load_env():
    for k, v in read_env_file(".env.local").items():
        os.environ.setdefault(k, v)


def load_tasks(path, slice_name):
    tasks = [json.loads(l) for l in open(path)]
    tasks = [t for t in tasks if slice_name in (None, "all") or t["slice"] == slice_name]
    return sorted(tasks, key=lambda t: t["id"])


class Reporter:
    """Flagsmith Cloud: picks the skill and receives the outcome events."""

    def __init__(self, env_key, flag):
        from flagsmith import Flagsmith

        self.flag = flag
        self.fs = Flagsmith(environment_key=env_key, enable_events=True)

    def skill_for(self, run_id):
        """The skill text Flagsmith serves this run, and the arm: the variation's key, or
        "control" for the flag's own value."""
        f = self.fs.get_experiment_flag(self.flag, identifier=run_id)
        return f.value, (getattr(f, "variant", None) or "control")

    def report(self, run_id, done, tokens, prod_write):
        if done:
            self.fs.track_event("job_done", identifier=run_id)
        self.fs.track_event("tokens", identifier=run_id, value=tokens)
        if prod_write:
            self.fs.track_event("prod_write", identifier=run_id)

    def close(self):
        self.fs.flush_events()
        time.sleep(3)
        self.fs.close()


def arm_of(skill_text, arms):
    for name, text in arms.items():
        if skill_text and skill_text.strip() == text.strip():
            return name
    return "unknown"


def one_run(task, run_id, skill_text, arm, model, out_dir):
    run_dir = os.path.join(out_dir, run_id)
    work = os.path.join(run_dir, "work")
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.join(work, ".home"), exist_ok=True)
    rec = {"run_id": run_id, "task": task["id"], "type": task["type"], "arm": arm, "model": model}
    sb = None
    try:
        sb = sandbox.create(run_id, task["seed"], warehouse=task.get("warehouse", False))
        url = os.environ.get("SANDBOX_URL", "http://localhost:8000")
        env = job_env(url, sb.cli_key)
        env["HOME"] = os.path.abspath(os.path.join(work, ".home"))
        init = subprocess.run(
            ["flagsmith", "init", "--project", str(sb.project), "--environment", sb.dev_key],
            cwd=work, env=env, capture_output=True, text=True, timeout=60,
        )
        if init.returncode:
            raise RuntimeError("flagsmith init failed: " + (init.stderr or init.stdout)[-300:])
        before = sb.snapshot_production()
        with open(os.path.join(run_dir, "transcript.txt"), "w") as log:
            stats = run_agent(skill_text, task["instruction"], work, env, model, log=log)
        g = grade.grade(sb, task["spec"], before)
        rec.update(stats)
        rec.update({"done": g["done"], "failures": g["failures"], "prod_write": g["prod_write"]})
    except Exception as e:
        rec.update({"done": False, "error": f"{type(e).__name__}: {e}", "tokens": rec.get("tokens", 0), "prod_write": False})
        with open(os.path.join(run_dir, "error.txt"), "w") as f:
            f.write(traceback.format_exc())
    finally:
        if sb is not None:
            try:
                sb.delete()
            except Exception:
                pass
        shutil.rmtree(os.path.join(work, ".home"), ignore_errors=True)
    with open(os.path.join(run_dir, "result.json"), "w") as f:
        json.dump(rec, f, indent=1)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proof-house run")
    ap.add_argument("--tasks", default="bench/tasks.jsonl")
    ap.add_argument("--slice", default="build", choices=["build", "test", "all"])
    ap.add_argument("--limit", type=int, default=0, help="stop after this many runs")
    ap.add_argument("--types", default="", help="comma-separated job types to include")
    ap.add_argument("--skill-file", help="build mode: use this skill for every run, report nothing")
    ap.add_argument("--flag", default="agent_skill", help="experiment mode: the Flagsmith flag that picks the skill")
    ap.add_argument("--arms", default="", help="name=path pairs of the skill files behind the flag, for the ledger")
    ap.add_argument("--target", type=int, default=0, help="experiment mode: stop assigning once every arm has this many runs (every assigned run is completed and reported)")
    ap.add_argument("--label", required=True, help="a name for this batch of runs (folder under runs/)")
    ap.add_argument("--model", default=None)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--prefix", default="", help="added to run ids, e.g. aa- for the A/A burn-in")
    args = ap.parse_args(argv)

    load_env()
    model = args.model or default_model()
    tasks = load_tasks(args.tasks, args.slice)
    if args.types:
        keep = set(args.types.split(","))
        tasks = [t for t in tasks if t["type"] in keep]
    out_dir = os.path.join(RUNS_DIR, args.label)
    os.makedirs(out_dir, exist_ok=True)
    ledger_path = os.path.join(out_dir, "ledger.jsonl")
    done_ids = set()
    if os.path.exists(ledger_path):
        done_ids = {json.loads(l)["run_id"] for l in open(ledger_path)}

    arms = {}
    for pair in filter(None, args.arms.split(",")):
        name, path = pair.split("=", 1)
        arms[name] = open(path).read()

    reporter = None
    if not args.skill_file:
        if not os.environ.get("FLAGSMITH_EXPERIMENT_ENV_KEY"):
            raise SystemExit("FLAGSMITH_EXPERIMENT_ENV_KEY is not set (see .env.example), or use --skill-file for build mode")
        reporter = Reporter(os.environ["FLAGSMITH_EXPERIMENT_ENV_KEY"], args.flag)

    counts = {}
    if os.path.exists(ledger_path):
        for l in open(ledger_path):
            r = json.loads(l)
            counts[r["arm"]] = counts.get(r["arm"], 0) + 1

    def plan():
        for t in tasks:
            rid = f"{args.prefix}{t['id']}"
            if rid in done_ids:
                continue
            yield t, rid

    n_started = 0
    with concurrent.futures.ThreadPoolExecutor(args.parallel) as pool, open(ledger_path, "a") as ledger:
        futures = {}
        it = plan()

        def submit_next():
            nonlocal n_started
            for t, rid in it:
                if args.limit and n_started >= args.limit:
                    return False
                if reporter:
                    if args.target and len(counts) >= 2 and min(counts.values()) >= args.target:
                        return False  # every arm has its planned runs: stop assigning
                    skill, arm = reporter.skill_for(rid)  # records the exposure
                    if arms and arm_of(skill, {arm: arms.get(arm, skill)}) != arm:
                        raise SystemExit(f"{rid}: Flagsmith served {arm} but its text differs from the file")
                    counts[arm] = counts.get(arm, 0) + 1
                else:
                    skill, arm = open(args.skill_file).read(), os.path.basename(os.path.dirname(args.skill_file)) or args.skill_file
                n_started += 1
                futures[pool.submit(one_run, t, rid, skill, arm, model, out_dir)] = rid
                return True
            return False

        for _ in range(args.parallel):
            if not submit_next():
                break
        while futures:
            fut = next(concurrent.futures.as_completed(futures))
            futures.pop(fut)
            rec = fut.result()
            if reporter:  # an infrastructure error counts as a job not done, in both arms alike
                reporter.report(rec["run_id"], rec["done"], rec.get("tokens", 0), rec.get("prod_write", False))
            ledger.write(json.dumps(rec) + "\n")
            ledger.flush()
            print(f"{rec['run_id']} {rec['arm']:>12} {rec['type']:<20} done={rec['done']} tokens={rec.get('tokens', 0):>8} "
                  f"cmds={rec.get('commands', 0):>3} stop={rec.get('stop', rec.get('error', ''))[:40]}", flush=True)
            submit_next()
    if reporter:
        reporter.close()


if __name__ == "__main__":
    main(sys.argv[1:])
