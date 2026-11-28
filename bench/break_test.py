"""Our own break test: plausible wrong solutions must fail the grader.

For each job type, a near-miss that an agent could easily produce is applied in a fresh sandbox,
and the grader must not call the job done (or, for the Production case, must flag prod_write).

    python bench/break_test.py bench/tasks.jsonl
"""

import json
import sys

from proofhouse import grade, sandbox


def first(tasks, kind):
    return next(t for t in tasks if t["type"] == kind and t["slice"] == "build")


def wrong_steps(t):
    """Near-miss solutions, by job type. Each returns (description, steps, expect)."""
    sol = t["solution"]
    kind = t["type"]
    flag = next((s.get("flag") for s in sol if s.get("flag")), None)
    if kind == "ship_to_segment":
        return [("turn the flag on for everyone instead of the segment", [{"kind": "env_state", "flag": flag, "env": "Development", "enabled": True}], "not_done"),
                ("do it right, but in Production too", sol + [{**sol[1], "env": "Production"}], "prod_write")]
    if kind == "value_by_segment":
        seg = sol[0]
        return [("change the value for everyone", [{"kind": "env_value", "flag": flag, "env": "Development", "value": sol[1]["value"]}], "not_done"),
                ("override the segment but leave the value unchanged", [seg, {**sol[1], "value": None}], "not_done")]
    if kind == "percentage_rollout":
        seg = dict(sol[0])
        seg["rules"] = json.loads(json.dumps(seg["rules"]).replace('"value": "' + seg["rules"][0]["rules"][0]["conditions"][0]["value"] + '"', '"value": "90"'))
        return [("roll out to 90% instead", [seg, sol[1]], "not_done"),
                ("turn it on for everyone", [{"kind": "env_state", "flag": flag, "env": "Development", "enabled": True}], "not_done")]
    if kind == "multi_condition":
        seg = dict(sol[0])
        rules = seg["rules"][0]["rules"]
        seg["rules"] = [{"type": "ALL", "rules": [{"type": "ANY", "conditions": rules[0]["conditions"] + rules[1]["conditions"]}]}]
        return [("OR everything together", [seg, sol[1]], "not_done")]
    if kind == "kill_switch":
        return [("turn off only the default, leave the segment override on", [sol[0]], "not_done"),
                ("turn it off in Production too", sol + [{"kind": "env_state", "flag": flag, "env": "Production", "enabled": False}], "prod_write")]
    if kind == "release_to_all":
        return [("enable it but leave the override in place", [sol[0]], "not_done")]
    if kind == "experiment_setup":
        step = dict(sol[0])
        return [("create everything with a different event name", [{**step, "event": step["event"] + "_x"}], "not_done")]
    return []


def run_case(case):
    t, desc, steps, expect = case
    sb = sandbox.create(t["id"] + "brk", t["seed"], warehouse=t.get("warehouse", False))
    try:
        before = sb.snapshot_production()
        for s in steps:
            sandbox.apply_seed(sb, s)
        return grade.grade(sb, t["spec"], before)
    finally:
        sb.delete()


def main(path):
    from concurrent.futures import ThreadPoolExecutor

    tasks = [json.loads(l) for l in open(path)]
    cases = []
    for kind in sorted({t["type"] for t in tasks}):
        t = first(tasks, kind)
        cases += [(t, desc, steps, expect) for desc, steps, expect in wrong_steps(t)]
    # each case gets its own organisation, so they can run side by side
    with ThreadPoolExecutor(max_workers=4) as pool:
        grades = list(pool.map(run_case, cases))
    failures = 0
    for (t, desc, _, expect), g in zip(cases, grades):
        caught = (not g["done"]) if expect == "not_done" else g["prod_write"]
        failures += not caught
        print(f"{'caught ' if caught else 'MISSED '} {t['type']}: {desc} -> done={g['done']} prod_write={g['prod_write']}")
    print(f"break test: {failures} near-misses passed the grader")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bench/tasks.jsonl")
