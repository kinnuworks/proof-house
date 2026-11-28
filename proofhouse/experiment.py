"""Sets up the Flagsmith Cloud side: the flag that serves the skill, the metrics and the experiment.

    python -m proofhouse.experiment setup --flag agent_skill --control skills/baseline/SKILL.md \
        --variant proof_house=skills/proof-house/SKILL.md --name "Proof House vs Flagsmith docs"
    python -m proofhouse.experiment setup --flag agent_skill_aa --control skills/baseline/SKILL.md \
        --variant baseline_copy=skills/baseline/SKILL.md --name "A/A burn-in"
    python -m proofhouse.experiment results --flag agent_skill [--refresh]

The skill text itself is the flag value, so whichever version Flagsmith serves is exactly what the
agent reads, and rolling out the winner is a flag change.
"""

import argparse
import json
import os
import sys

from .fs import FlagsmithError, cloud_admin, read_env_file



# Written down before the main run (evidence/EVAL_PLAN.md); used when --hypothesis isn't given.
DEFAULT_HYPOTHESIS = (
    "Coding agents given the Proof House skill use fewer tokens per Flagsmith job than agents given "
    "Flagsmith's own agent docs, without finishing fewer jobs or changing Production when the job "
    "didn't ask for it."
)

def env():
    vals = {**read_env_file(".env.local"), **os.environ}
    return vals["FLAGSMITH_EXPERIMENT_ENV_KEY"], int(vals["FLAGSMITH_EXPERIMENT_PROJECT"])


METRICS = [
    # name, aggregation, direction, expected direction in this experiment
    ("tokens", "mean", "down", "decrease"),
    ("job_done", "occurrence", "up", "not_decrease"),
    ("prod_write", "occurrence", "down", "not_increase"),
]


def get_metric(a, env_key, name, aggregation, direction):
    for m in a.all(f"/environments/{env_key}/experiment-metrics/"):
        if m["name"] == name:
            return m
    return a.post(
        f"/environments/{env_key}/experiment-metrics/",
        {"name": name, "aggregation": aggregation, "direction": direction, "definition": {"version": 1, "event": name}},
    )


def feature_by_name(a, project, name):
    for f in a.all(f"/projects/{project}/features/"):
        if f["name"] == name:
            return f
    return None


def setup(args):
    a = cloud_admin()
    env_key, project = env()
    if feature_by_name(a, project, args.flag):
        sys.exit(f"{args.flag} already exists; refusing to change a flag that may be in a running experiment")
    control = open(args.control).read()
    vname, vpath = args.variant.split("=", 1)
    variant = open(vpath).read()
    f = a.post(
        f"/projects/{project}/features/",
        {
            "name": args.flag,
            "description": args.description,
            "default_enabled": True,
            "initial_value": control,
            "multivariate_options": [{"type": "unicode", "string_value": variant, "default_percentage_allocation": 0}],
        },
    )
    opt = f["multivariate_options"][0]
    a.put(
        f"/projects/{project}/features/{f['id']}/mv-options/{opt['id']}/",
        {"type": "unicode", "string_value": variant, "default_percentage_allocation": 0, "key": vname, "feature": f["id"]},
    )
    # The stored values must be the files, byte for byte.
    back = a.get(f"/projects/{project}/features/{f['id']}/")
    stored_variant = back["multivariate_options"][0]["string_value"]
    if stored_variant.rstrip("\n") != variant.rstrip("\n"):
        sys.exit(f"variant value was changed on save ({len(stored_variant)} of {len(variant)} chars)")
    metrics = []
    for name, agg, direction, expected in METRICS:
        m = get_metric(a, env_key, name, agg, direction)
        metrics.append({"metric": m["id"], "expected_direction": expected})
    e = a.post(
        f"/environments/{env_key}/experiments/",
        {
            "feature": f["id"],
            "name": args.name,
            "hypothesis": args.hypothesis,
            "metrics": metrics,
            "experiment_rollout": {
                "enabled": True,
                "rollout_percentage": 100,
                "feature_state_value": {"type": "string", "value": control},
                "multivariate_feature_state_values": [{"multivariate_feature_option": opt["id"], "percentage_allocation": 50}],
            },
        },
    )
    if args.start:
        a.post(f"/environments/{env_key}/experiments/{e['id']}/start/")
    print(json.dumps({"feature": f["id"], "variant_option": opt["id"], "experiment": e["id"], "started": args.start}))


def find_experiment(a, env_key, project, flag):
    f = feature_by_name(a, project, flag)
    if not f:
        sys.exit(f"no flag {flag}")
    for e in a.all(f"/environments/{env_key}/experiments/"):
        fid = e["feature"]["id"] if isinstance(e["feature"], dict) else e["feature"]
        if fid == f["id"]:
            return f, e
    sys.exit(f"no experiment on {flag}")


def results(args):
    a = cloud_admin()
    env_key, project = env()
    f, e = find_experiment(a, env_key, project, args.flag)
    if args.refresh:
        try:
            a.post(f"/environments/{env_key}/experiments/{e['id']}/results/refresh/")
        except FlagsmithError as err:
            print(f"refresh not done: {err}", file=sys.stderr)
    r = a.get(f"/environments/{env_key}/experiments/{e['id']}/results/")
    print(json.dumps({"experiment": e["id"], "status": e.get("status"), "results": r}, indent=1))


def approve(args):
    """Shows the committed rule's verdict and, only when a person types the exact approval phrase,
    completes the experiment with the winner rolled out (Flagsmith v2.295.0: choose the rollout
    when completing). Nothing changes without that phrase."""
    from .report import decide, flagsmith_inference, load, summarise

    a = cloud_admin()
    env_key, project = env()
    f, e = find_experiment(a, env_key, project, args.flag)
    ours = summarise(load(args.label), "control", args.variant)
    fs = flagsmith_inference(args.flag)
    verdict = decide(ours, fs, args.variant, args.target)
    print(json.dumps(verdict, indent=1, default=str))
    if verdict["decision"] != "skill wins" and not args.allow_control:
        print("The rule did not pick the skill. To roll out control instead, rerun with --allow-control.")
        return
    opt = next(o for o in f["multivariate_options"] if o.get("key") == args.variant)
    decision = "variant" if verdict["decision"] == "skill wins" else "control"
    phrase = f"approve {args.flag} {decision}"
    print(f"\nThis completes experiment {e['id']} and makes `{args.flag}` serve {decision!r} to every agent.")
    typed = input(f"Type '{phrase}' to approve: ").strip()
    if typed != phrase:
        print("Not approved. Nothing changed.")
        return
    body = {"rollout_decision": decision}
    if decision == "variant":
        body["rollout_variant"] = opt["id"]
    out = a.post(f"/environments/{env_key}/experiments/{e['id']}/complete/", body)
    print(json.dumps({"experiment": e["id"], "status": out.get("status"), "rollout_decision": out.get("rollout_decision"), "rollout_variant": out.get("rollout_variant")}))


def install(args):
    """Writes the skill the flag serves now to an agent's skills folder."""
    from flagsmith import Flagsmith

    env_key, _ = env()
    fs = Flagsmith(environment_key=env_key)
    flags = fs.get_identity_flags(identifier=args.identity)
    text = flags.get_feature_value(args.flag)
    if not text:
        sys.exit(f"{args.flag} serves no value")
    dest = os.path.expanduser(args.dest)
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, "SKILL.md")
    with open(path, "w") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    name = next((l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith("name:")), "?")
    print(f"installed skill {name!r} ({len(text):,} characters) to {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proof-house experiment")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--flag", required=True)
    s.add_argument("--control", required=True)
    s.add_argument("--variant", required=True, help="key=path")
    s.add_argument("--name", required=True)
    s.add_argument("--hypothesis", default=DEFAULT_HYPOTHESIS)
    s.add_argument("--description", default="")
    s.add_argument("--start", action="store_true")
    r = sub.add_parser("results")
    r.add_argument("--flag", required=True)
    r.add_argument("--refresh", action="store_true")
    p = sub.add_parser("approve")
    p.add_argument("--flag", default="agent_skill")
    p.add_argument("--label", default="main")
    p.add_argument("--variant", default="proof_house")
    p.add_argument("--target", type=int, default=150)
    p.add_argument("--allow-control", action="store_true")
    i = sub.add_parser("install")
    i.add_argument("--flag", default="agent_skill")
    i.add_argument("--identity", default="skill-installer")
    i.add_argument("--dest", default="~/.claude/skills/flagsmith-jobs")
    args = ap.parse_args(argv)
    {"setup": setup, "results": results, "approve": approve, "install": install}[args.cmd](args)


if __name__ == "__main__":
    main(sys.argv[1:])
