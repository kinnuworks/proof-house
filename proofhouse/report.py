"""Reads a batch of runs: our own numbers from the ledger, next to Flagsmith's results.

    python -m proofhouse.report --label main --flag agent_skill --control control --variant proof_house

Our numbers: per-arm counts, the share of jobs done (Wilson interval), mean tokens per job, and
bootstrap intervals (seed 2026, 10,000 draws) for the token ratio and the done-share difference,
plus a sample ratio check (chi-squared against the planned 50/50 split), because Flagsmith's own
srm_p_value comes back empty. Then the committed success rule from evidence/EVAL_PLAN.md.
"""

import argparse
import json
import math
import os
import random
import statistics


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def bootstrap(a, b, stat, draws=10000, seed=2026):
    rng = random.Random(seed)
    vals = []
    for _ in range(draws):
        sa = [a[rng.randrange(len(a))] for _ in a]
        sb = [b[rng.randrange(len(b))] for _ in b]
        vals.append(stat(sa, sb))
    vals.sort()
    return vals[int(0.025 * draws)], vals[int(0.975 * draws) - 1]


def srm_p(n_a, n_b):
    """Two-sided chi-squared test (1 df) of an expected 50/50 split."""
    n = n_a + n_b
    if n == 0:
        return None
    exp = n / 2
    chi = (n_a - exp) ** 2 / exp + (n_b - exp) ** 2 / exp
    return math.erfc(math.sqrt(chi / 2))


def load(label):
    path = os.path.join("runs", label, "ledger.jsonl")
    if not os.path.exists(path):
        raise SystemExit(f"no runs labelled {label!r}: {path} doesn't exist (labels: {', '.join(sorted(os.listdir('runs'))) if os.path.isdir('runs') else 'none'})")
    rows = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SystemExit(f"{path}, line {n}: not a JSON ledger line ({e.msg})") from None
    rows = [r for r in rows if not r.get("skipped")]
    if not rows:
        raise SystemExit(f"{path} has no graded runs yet")
    return rows


def summarise(rows, control, variant):
    arms = {control: [r for r in rows if r["arm"] == control], variant: [r for r in rows if r["arm"] == variant]}
    out = {"arms": {}}
    for name, rs in arms.items():
        toks = [r.get("tokens", 0) for r in rs]
        done = sum(1 for r in rs if r["done"])
        out["arms"][name] = {
            "n": len(rs),
            "done": done,
            "done_share": done / len(rs) if rs else None,
            "done_wilson": wilson(done, len(rs)),
            "tokens_mean": statistics.mean(toks) if toks else None,
            "tokens_median": statistics.median(toks) if toks else None,
            "prod_write": sum(1 for r in rs if r.get("prod_write")),
            "errors": sum(1 for r in rs if "error" in r),
            "commands_mean": statistics.mean([r.get("commands", 0) for r in rs]) if rs else None,
        }
    a, b = arms[variant], arms[control]
    if a and b:
        ta, tb = [r.get("tokens", 0) for r in a], [r.get("tokens", 0) for r in b]
        da, db = [1 if r["done"] else 0 for r in a], [1 if r["done"] else 0 for r in b]
        pa, pb = [1 if r.get("prod_write") else 0 for r in a], [1 if r.get("prod_write") else 0 for r in b]
        out["token_ratio"] = statistics.mean(ta) / statistics.mean(tb)
        out["token_ratio_ci"] = bootstrap(ta, tb, lambda x, y: statistics.mean(x) / statistics.mean(y))
        out["done_diff"] = statistics.mean(da) - statistics.mean(db)
        out["done_diff_ci"] = bootstrap(da, db, lambda x, y: statistics.mean(x) - statistics.mean(y))
        out["prod_write_diff_ci"] = bootstrap(pa, pb, lambda x, y: statistics.mean(x) - statistics.mean(y))
        out["srm_p"] = srm_p(len(a), len(b))
        by_type = {}
        for t in sorted({r["type"] for r in rows}):
            xa = [r.get("tokens", 0) for r in a if r["type"] == t]
            xb = [r.get("tokens", 0) for r in b if r["type"] == t]
            if xa and xb:
                by_type[t] = {
                    "n": [len(xa), len(xb)],
                    "tokens_mean": [round(statistics.mean(xa)), round(statistics.mean(xb))],
                    "done": [sum(1 for r in a if r["type"] == t and r["done"]), sum(1 for r in b if r["type"] == t and r["done"])],
                }
        out["by_type"] = by_type
    return out


def flagsmith_inference(flag):
    from .experiment import cloud_admin, env, find_experiment

    a = cloud_admin()
    env_key, project = env()
    _, e = find_experiment(a, env_key, project, flag)
    r = (a.get(f"/environments/{env_key}/experiments/{e['id']}/results/") or {}).get("results") or {}
    p = r.get("payload") or {}
    names = {m["id"]: m["name"] for m in a.all(f"/environments/{env_key}/experiment-metrics/")}
    detail = a.get(f"/environments/{env_key}/experiments/{e['id']}/")
    out = {"experiment": e["id"], "status": detail.get("status"), "ended_at": detail.get("ended_at"),
           "rollout_decision": detail.get("rollout_decision"), "as_of": r.get("as_of"), "is_final": r.get("is_final"), "srm_p_value": p.get("srm_p_value"), "metrics": {}}
    for m in p.get("metrics", []):
        out["metrics"][names.get(m["metric_id"], m["metric_id"])] = {
            "variants": m["variants"],
            "inference": m.get("inference"),
        }
    return out


def decide(ours, fs, variant, target):
    """The committed success rule (evidence/EVAL_PLAN.md, Changes after the first run)."""
    reasons = []
    n_ok = all(v["n"] >= target for v in ours["arms"].values())
    if not n_ok:
        reasons.append(f"planned sample not reached ({[v['n'] for v in ours['arms'].values()]} of {target} per arm)")
    inf = ((fs or {}).get("metrics", {}).get("tokens") or {}).get("inference") or {}
    ctw = (inf.get(variant) or {}).get("chance_to_win")
    # tokens: lower is better, so the skill "wins" when Flagsmith's chance that it beats control on
    # a decrease is above 95%; Flagsmith reports chance_to_win for the metric's expected direction.
    if ctw is None:
        reasons.append("Flagsmith shows no inference for tokens yet")
    lo, hi = ours.get("token_ratio_ci", (None, None))
    dlo, _ = ours.get("done_diff_ci", (None, None))
    plo, _ = ours.get("prod_write_diff_ci", (None, None))
    checks = {
        "flagsmith_chance_to_win_tokens": ctw,
        "token_ratio_ci_high_below_1": hi is not None and hi < 1.0,
        "job_done_guardrail_low_above_minus_5pts": dlo is not None and dlo > -0.05,
        "prod_write_not_up": plo is not None and plo <= 0.0,
        "srm_ok": (ours.get("srm_p") or 1) >= 0.001,
    }
    won = n_ok and ctw is not None and ctw > 0.95 and all(v for k, v in checks.items() if k != "flagsmith_chance_to_win_tokens")
    return {"decision": "skill wins" if won else "not decided", "checks": checks, "reasons": reasons}


SAVED_READS = {"main": ("flagsmith",), "replication-r2": ("replication", "flagsmith")}


def saved_flagsmith(label, path=os.path.join("site", "data.json")):
    """Flagsmith's own read as saved in the results snapshot, for rerunning the report without a
    Flagsmith Cloud key. None for a label the snapshot doesn't hold."""
    keys = SAVED_READS.get(label)
    if not keys:
        return None
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), path)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        node = json.load(f)
    for k in keys:
        node = (node or {}).get(k)
    return node or None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proof-house report")
    ap.add_argument("--label", required=True)
    ap.add_argument("--flag", default="agent_skill")
    ap.add_argument("--control", default="control")
    ap.add_argument("--variant", default="proof_house")
    ap.add_argument("--target", type=int, default=150)
    ap.add_argument("--no-flagsmith", action="store_true",
                    help="don't call Flagsmith Cloud; use Flagsmith's read saved in site/data.json")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    from .runner import load_env

    load_env()
    ours = summarise(load(args.label), args.control, args.variant)
    fs = saved_flagsmith(args.label) if args.no_flagsmith else flagsmith_inference(args.flag)
    verdict = decide(ours, fs, args.variant, args.target)
    out = {"ours": ours, "flagsmith": fs, "rule": verdict}
    if args.json:
        print(json.dumps(out, indent=1, default=str))
        return
    for name, v in ours["arms"].items():
        lo, hi = v["done_wilson"]
        print(f"{name:>14}: n={v['n']:>3} done {v['done']}/{v['n']} ({lo:.0%}-{hi:.0%}) mean tokens {math.floor(v['tokens_mean'] + 0.5):,} "
              f"median {math.floor(v['tokens_median'] + 0.5):,} commands {v['commands_mean']:.1f} prod_write {v['prod_write']} errors {v['errors']}")
    if "token_ratio" in ours:
        lo, hi = ours["token_ratio_ci"]
        dlo, dhi = ours["done_diff_ci"]
        print(f"token ratio {args.variant}/{args.control}: {ours['token_ratio']:.3f} (95% bootstrap {lo:.3f} to {hi:.3f})")
        print(f"done-share difference: {ours['done_diff']:+.3f} (95% bootstrap {dlo:+.3f} to {dhi:+.3f})")
        print(f"sample ratio check: p = {ours['srm_p']:.3f}")
    if fs:
        source = "saved in site/data.json, not fetched live" if args.no_flagsmith else "fetched live"
        print(f"Flagsmith experiment {fs['experiment']} as of {fs['as_of']} ({source}; final={fs['is_final']}, srm_p_value={fs['srm_p_value']})")
        for m, d in fs["metrics"].items():
            ns = {k: v["n"] for k, v in d["variants"].items()}
            print(f"  {m}: n={ns} inference={json.dumps(d['inference'])}")
    print(f"rule: {verdict['decision']}  {verdict['checks']}  {'; '.join(verdict['reasons'])}")


if __name__ == "__main__":
    main()
