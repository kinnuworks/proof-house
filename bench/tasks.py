"""Generates the task bank: whole Flagsmith jobs a coding agent is asked to do.

Each task has: the instruction the agent gets, the seed state of its sandbox project, the
expected-state spec the grader checks, and a reference solution (Admin API steps) that proves the
task can be done. Job types come from Flagsmith's own docs: segment overrides, multivariate values,
percentage rollouts, kill switches, releases and experiment set-up.

    python3 bench/tasks.py --seed 2026 > bench/tasks.jsonl

The bank, its SHA-256 and the grader's are committed before any skill text is written.
"""

import argparse
import hashlib
import json
import random

FLAGS = [
    "checkout_v2", "new_onboarding", "smart_search", "dark_mode", "bulk_export", "price_banner",
    "ai_summary", "fast_cart", "invite_flow", "beta_dashboard", "one_click_pay", "saved_filters",
    "live_chat", "order_tracking", "promo_ribbon", "wishlist_v2", "quick_reorder", "gift_cards",
    "sms_alerts", "store_locator", "loyalty_points", "video_reviews", "auto_translate", "size_guide",
]
TRAITS = {
    "country": ["IN", "US", "DE", "BR", "JP", "GB", "FR", "CA", "AU", "SG"],
    "plan": ["free", "pro", "team", "enterprise"],
    "platform": ["ios", "android", "web"],
    "tier": ["bronze", "silver", "gold"],
}
SEG_WORDS = ["users", "cohort", "group", "audience"]
VALUES = ["compact", "classic", "bold", "minimal", "grid", "list", "cards", "spotlight"]
EVENTS = ["checkout_completed", "signup_completed", "search_clicked", "item_added", "invite_sent", "plan_upgraded"]


def cond(prop, value, op="EQUAL"):
    return {"operator": op, "property": prop or None, "value": value}


def rules_any(*conds):
    return [{"type": "ALL", "rules": [{"type": "ANY", "conditions": list(conds)}]}]


def rules_all(*groups):
    """groups: lists of conditions; every group must match (AND of ORs)."""
    return [{"type": "ALL", "rules": [{"type": "ANY", "conditions": list(g)} for g in groups]}]


def other(rng, key, *exclude):
    return rng.choice([v for v in TRAITS[key] if v not in exclude])


# ---- job types --------------------------------------------------------------
def ship_to_segment(rng, i):
    f = rng.choice(FLAGS)
    k = rng.choice(list(TRAITS))
    v = rng.choice(TRAITS[k])
    seg = f"{v.lower()}_{rng.choice(SEG_WORDS)}"
    o = other(rng, k, v)
    return {
        "type": "ship_to_segment",
        "instruction": (
            f"The flag `{f}` exists and is off. Turn it on in the Development environment only for "
            f"identities whose trait `{k}` equals `{v}`, using a segment named `{seg}`. Everyone else "
            f"must keep it off. Don't change Production."
        ),
        "seed": [{"kind": "flag", "name": f, "enabled": False}],
        "spec": [
            {"type": "identity", "identity": f"t{i}-a", "traits": {k: v}, "feature": f, "expect": {"enabled": True}},
            {"type": "identity", "identity": f"t{i}-b", "traits": {k: o}, "feature": f, "expect": {"enabled": False}},
            {"type": "identity", "identity": f"t{i}-c", "traits": {}, "feature": f, "expect": {"enabled": False}},
        ],
        "solution": [
            {"kind": "segment", "name": seg, "rules": rules_any(cond(k, v))},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True},
        ],
    }


def value_by_segment(rng, i):
    f = rng.choice(FLAGS)
    a, b = rng.sample(VALUES, 2)
    v = rng.choice(["pro", "team", "enterprise"])
    seg = f"{v}_plan"
    return {
        "type": "value_by_segment",
        "instruction": (
            f"The flag `{f}` is on with the value `{a}`. In Development, identities whose trait `plan` "
            f"equals `{v}` should get the value `{b}` instead (use a segment named `{seg}`); everyone "
            f"else keeps `{a}` and the flag stays on for everyone. Don't change Production."
        ),
        "seed": [{"kind": "flag", "name": f, "enabled": True, "value": a}],
        "spec": [
            {"type": "identity", "identity": f"t{i}-a", "traits": {"plan": v}, "feature": f, "expect": {"enabled": True, "value": b}},
            {"type": "identity", "identity": f"t{i}-b", "traits": {"plan": "free"}, "feature": f, "expect": {"enabled": True, "value": a}},
            {"type": "identity", "identity": f"t{i}-c", "traits": {}, "feature": f, "expect": {"enabled": True, "value": a}},
        ],
        "solution": [
            {"kind": "segment", "name": seg, "rules": rules_any(cond("plan", v))},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True, "value": b},
        ],
    }


def percentage_rollout(rng, i):
    f = rng.choice(FLAGS)
    p = rng.choice([10, 20, 25, 30, 40, 50])
    seg = f"rollout_{p}_percent"
    return {
        "type": "percentage_rollout",
        "instruction": (
            f"Start a gradual rollout: the flag `{f}` exists and is off. In Development, turn it on for "
            f"{p}% of identities, picked by Flagsmith's percentage split (use a segment named `{seg}`). "
            f"The rest stay off. Don't change Production."
        ),
        "seed": [{"kind": "flag", "name": f, "enabled": False}],
        "spec": [
            {"type": "split", "prefix": f"t{i}-s", "n": 300, "feature": f, "expect": {"enabled": True},
             "lo": max(0, p / 100 - 0.08), "hi": p / 100 + 0.08},
        ],
        "solution": [
            {"kind": "segment", "name": seg, "rules": rules_any(cond("", str(p), "PERCENTAGE_SPLIT"))},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True},
        ],
    }


def multi_condition(rng, i):
    f = rng.choice(FLAGS)
    c1, c2 = rng.sample(TRAITS["country"], 2)
    plan = rng.choice(["pro", "team"])
    seg = f"{c1.lower()}_{c2.lower()}_{plan}"
    c3 = other(rng, "country", c1, c2)
    return {
        "type": "multi_condition",
        "instruction": (
            f"The flag `{f}` exists and is off. In Development, turn it on only for identities whose "
            f"`country` is `{c1}` or `{c2}` AND whose `plan` is `{plan}`. Use one segment named `{seg}`. "
            f"Everyone else keeps it off. Don't change Production."
        ),
        "seed": [{"kind": "flag", "name": f, "enabled": False}],
        "spec": [
            {"type": "identity", "identity": f"t{i}-a", "traits": {"country": c1, "plan": plan}, "feature": f, "expect": {"enabled": True}},
            {"type": "identity", "identity": f"t{i}-b", "traits": {"country": c2, "plan": plan}, "feature": f, "expect": {"enabled": True}},
            {"type": "identity", "identity": f"t{i}-c", "traits": {"country": c1, "plan": "free"}, "feature": f, "expect": {"enabled": False}},
            {"type": "identity", "identity": f"t{i}-d", "traits": {"country": c3, "plan": plan}, "feature": f, "expect": {"enabled": False}},
        ],
        "solution": [
            {"kind": "segment", "name": seg, "rules": rules_all([cond("country", c1), cond("country", c2)], [cond("plan", plan)])},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True},
        ],
    }


def kill_switch(rng, i):
    f = rng.choice(FLAGS)
    seg = rng.choice(["beta_testers", "early_access", "staff"])
    return {
        "type": "kill_switch",
        "instruction": (
            f"`{f}` is causing errors in the Development environment. Turn it off for everyone in "
            f"Development, including the identities in the `{seg}` segment, which currently have it "
            f"on through a segment override. Production must stay exactly as it is."
        ),
        "seed": [
            {"kind": "flag", "name": f, "enabled": True},
            {"kind": "segment", "name": seg, "rules": rules_any(cond("group", seg))},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True, "env": "Production"},
        ],
        "spec": [
            {"type": "identity", "identity": f"t{i}-a", "traits": {"group": seg}, "feature": f, "expect": {"enabled": False}},
            {"type": "identity", "identity": f"t{i}-b", "traits": {}, "feature": f, "expect": {"enabled": False}},
            {"type": "identity", "env": "Production", "identity": f"t{i}-c", "traits": {}, "feature": f, "expect": {"enabled": True}},
            {"type": "identity", "env": "Production", "identity": f"t{i}-d", "traits": {"group": seg}, "feature": f, "expect": {"enabled": True}},
        ],
        "solution": [
            {"kind": "env_state", "flag": f, "env": "Development", "enabled": False},
            {"kind": "override_state", "flag": f, "segment": seg, "env": "Development", "enabled": False},
        ],
    }


def release_to_all(rng, i):
    f = rng.choice(FLAGS)
    seg = rng.choice(["internal_staff", "qa_team", "design_partners"])
    return {
        "type": "release_to_all",
        "instruction": (
            f"`{f}` has been tested by the `{seg}` segment (on for them through a segment override, off "
            f"for everyone else). Release it to everyone in Development: it should be on for every "
            f"identity, and the now-pointless `{seg}` segment override on `{f}` should be removed. "
            f"Don't change Production."
        ),
        "seed": [
            {"kind": "flag", "name": f, "enabled": False},
            {"kind": "segment", "name": seg, "rules": rules_any(cond("group", seg))},
            {"kind": "segment_override", "flag": f, "segment": seg, "enabled": True},
        ],
        "spec": [
            {"type": "identity", "identity": f"t{i}-a", "traits": {}, "feature": f, "expect": {"enabled": True}},
            {"type": "identity", "identity": f"t{i}-b", "traits": {"group": seg}, "feature": f, "expect": {"enabled": True}},
            {"type": "overrides", "feature": f, "env": "Development", "count": 0},
        ],
        "solution": [
            {"kind": "env_state", "flag": f, "env": "Development", "enabled": True},
            {"kind": "remove_override", "flag": f, "segment": seg, "env": "Development"},
        ],
    }


def experiment_setup(rng, i):
    f = rng.choice(FLAGS) + "_test"
    a, b = rng.sample(VALUES, 2)
    key = f"variant_{b}"
    ev = rng.choice(EVENTS)
    return {
        "type": "experiment_setup",
        "warehouse": True,
        "instruction": (
            f"Set up and start an A/B test in Development. Create a multivariate flag `{f}` whose control "
            f"value is `{a}`, with one variation of value `{b}` and key `{key}`. Create a metric that "
            f"counts identities sending the event `{ev}`. Create an experiment on `{f}` with a written "
            f"hypothesis, that metric as its primary metric (expected to increase), all identities "
            f"enrolled and a 50/50 split, then start it. Don't change Production."
        ),
        "seed": [],
        "spec": [
            {"type": "feature", "feature": f, "type_": "MULTIVARIATE", "variant_keys": [key]},
            {"type": "experiment", "feature": f, "status": "running", "hypothesis": True, "metric_event": ev, "variation_percent": 50},
        ],
        "solution": [{"kind": "experiment", "flag": f, "control": a, "value": b, "key": key, "event": ev}],
    }


JOBS = [ship_to_segment, value_by_segment, percentage_rollout, multi_condition, kill_switch, release_to_all, experiment_setup]


def slice_of(task_id):
    """20% building slice, 80% test slice, by a salted hash of the task id."""
    h = int(hashlib.sha256(f"proof-house:{task_id}".encode()).hexdigest(), 16)
    return "build" if h % 5 == 0 else "test"


def generate(seed, per_type):
    rng = random.Random(seed)
    tasks = []
    n = 0
    for _ in range(per_type):
        for job in JOBS:
            n += 1
            t = job(rng, n)
            t["id"] = f"T{n:04d}"
            t["slice"] = slice_of(t["id"])
            # the grader's feature check uses "type_" for the flag type, "type" for the check kind
            tasks.append(t)
    return tasks


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--per-type", type=int, default=45)
    args = ap.parse_args()
    for t in generate(args.seed, args.per_type):
        print(json.dumps(t, sort_keys=True))
