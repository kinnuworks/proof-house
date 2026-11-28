"""A quick head-to-head between two skill files, for a pull request that edits a skill.

    proof-house duel --base skills/proof-house/SKILL.md --head path/to/new/SKILL.md --per-type 2

Runs the same building-slice jobs with each skill (two per job type by default), grades each on the
sandbox's real state, and prints a Markdown summary: jobs done and mean tokens per side, per job
type, and whether the head skill looks better, worse or about the same. It is a smoke test for a
change, not the pre-registered experiment: with 14 jobs a side it can only catch large changes.
The real decision is a Flagsmith experiment (`proof-house experiment setup` and `proof-house run`).
"""

import argparse
import json
import os
import statistics
import sys

from .runner import load_env, load_tasks, one_run


def pick(tasks, per_type):
    seen, out = {}, []
    for t in tasks:
        if seen.get(t["type"], 0) < per_type:
            seen[t["type"]] = seen.get(t["type"], 0) + 1
            out.append(t)
    return out


def stats(rs):
    toks = [r.get("tokens", 0) for r in rs]
    return sum(1 for r in rs if r["done"]), len(rs), statistics.mean(toks) if toks else 0


def verdict(base, head):
    """The duel's call. Runs that failed to start (an infrastructure error) aren't evidence either
    way, so any of them makes the duel "not decided" rather than quietly counting as failures."""
    errors = sum(1 for r in base + head if r.get("error"))
    if errors:
        return f"not decided: {errors} of {len(base) + len(head)} runs failed to start (infrastructure, not the skill)"
    bd, _, bt = stats(base)
    hd, _, ht = stats(head)
    ratio = ht / bt if bt else float("nan")
    if hd < bd:
        return "worse: the new skill finished fewer jobs"
    if ratio < 0.8:
        return "better: same or more jobs done with at least 20% fewer tokens"
    if ratio > 1.2:
        return "worse: at least 20% more tokens per job"
    return "about the same"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proof-house duel")
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--tasks", default="bench/tasks.jsonl")
    ap.add_argument("--per-type", type=int, default=2)
    ap.add_argument("--model", default=None)
    ap.add_argument("--label", default="duel")
    ap.add_argument("--out", default="duel-summary.md")
    args = ap.parse_args(argv)
    load_env()
    model = args.model or os.environ.get("PROOFHOUSE_MODEL", "claude-sonnet-5-5")
    tasks = pick(load_tasks(args.tasks, "build"), args.per_type)
    out_dir = os.path.join("runs", args.label)
    results = {"base": [], "head": []}
    for side, path in (("base", args.base), ("head", args.head)):
        skill = open(path).read()
        for t in tasks:
            rec = one_run(t, f"{side}-{t['id']}", skill, side, model, out_dir)
            results[side].append(rec)
            print(f"{side} {t['id']} {t['type']:<20} done={rec['done']} tokens={rec.get('tokens', 0)}", flush=True)

    bd, bn, bt = stats(results["base"])
    hd, hn, ht = stats(results["head"])
    ratio = ht / bt if bt else float("nan")
    v = verdict(results["base"], results["head"])
    errors = [r for r in results["base"] + results["head"] if r.get("error")]
    for r in errors[:3]:
        print(f"run {r.get('run_id')} failed to start: {r['error']}", file=sys.stderr)
    lines = [
        "## Proof House skill duel",
        "",
        f"{hn} building-slice Flagsmith jobs per side, graded on the sandbox's real state. A smoke test for this change, not the pre-registered experiment.",
        "",
        "| | Jobs done | Mean tokens per job |",
        "|---|---|---|",
        f"| base `{args.base}` | {bd}/{bn} | {bt:,.0f} |",
        f"| head `{args.head}` | {hd}/{hn} | {ht:,.0f} |",
        "",
        f"Token ratio head/base: {ratio:.2f}. Verdict: **{v}**.",
        "",
        "| Job type | Done (head / base) | Mean tokens (head / base) |",
        "|---|---|---|",
    ]
    for kind in sorted({t["type"] for t in tasks}):
        h = [r for r in results["head"] if r["type"] == kind]
        b = [r for r in results["base"] if r["type"] == kind]
        lines.append(
            f"| {kind.replace('_', ' ')} | {sum(r['done'] for r in h)}/{len(h)} / {sum(r['done'] for r in b)}/{len(b)} | "
            f"{statistics.mean([r.get('tokens', 0) for r in h]):,.0f} / {statistics.mean([r.get('tokens', 0) for r in b]):,.0f} |"
        )
    text = "\n".join(lines) + "\n"
    open(args.out, "w").write(text)
    print(text)
    json.dump(results, open(os.path.join(out_dir, "duel.json"), "w"), default=str)
    sys.exit(2 if v.startswith("not decided") else 1 if v.startswith("worse") else 0)


if __name__ == "__main__":
    main()
