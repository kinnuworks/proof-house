"""Runs each task's reference solution in a fresh sandbox and grades it: every task in the bank must
pass when solved and fail when left alone. Used by ./check.sh on a sample of each job type."""

import json
import sys

from proofhouse import grade, sandbox


def check_task(t):
    sb = sandbox.create(t["id"] + "ref", t["seed"], warehouse=t.get("warehouse", False))
    try:
        before = sb.snapshot_production()
        empty = grade.grade(sb, t["spec"], before)
        for step in t["solution"]:
            sandbox.apply_seed(sb, step)
        solved = grade.grade(sb, t["spec"], before)
        return empty, solved
    finally:
        sb.delete()


if __name__ == "__main__":
    tasks = [json.loads(l) for l in open(sys.argv[1])]
    per_type = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    seen, bad = {}, 0
    for t in tasks:
        if seen.get(t["type"], 0) >= per_type:
            continue
        seen[t["type"]] = seen.get(t["type"], 0) + 1
        empty, solved = check_task(t)
        ok = (not empty["done"]) and solved["done"] and not solved["prod_write"]
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {t['id']} {t['type']}: unsolved done={empty['done']}, solved done={solved['done']} prod_write={solved['prod_write']} {solved['failures'][:2]}")
    sys.exit(1 if bad else 0)
