"""Grades a finished job from the sandbox project's real state.

Nothing here is a judgement call. Identity checks ask the Flagsmith server itself which flags an
identity with given traits resolves to (the same endpoint the SDKs call, with a transient identity
so grading leaves no trace). Admin checks read the project's objects back through the Admin API.
A job is done only when every check in its spec passes.
"""

import json
import urllib.request

from .fs import FlagsmithError


def resolve(sb, env_name, identifier, traits):
    """The flags Flagsmith serves this identity in this environment, as {name: (enabled, value)}."""
    key = sb.envs[env_name]["api_key"]
    body = {
        "identifier": identifier,
        "traits": [{"trait_key": k, "trait_value": v} for k, v in (traits or {}).items()],
        "transient": True,
    }
    req = urllib.request.Request(
        sb.admin.base + "/identities/",
        method="POST",
        data=json.dumps(body).encode(),
        headers={"X-Environment-Key": key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    out = {}
    for f in data.get("flags", []):
        out[f["feature"]["name"]] = (f.get("enabled"), f.get("feature_state_value"))
    return out


def _same_value(a, b):
    if a is None or b is None:
        return a == b
    return str(a) == str(b)


def check_identity(sb, c):
    flags = resolve(sb, c.get("env", "Development"), c["identity"], c.get("traits"))
    if c["feature"] not in flags:
        return False, f"{c['feature']} not served to {c['identity']}"
    enabled, value = flags[c["feature"]]
    exp = c["expect"]
    if "enabled" in exp and enabled != exp["enabled"]:
        return False, f"{c['feature']} for {c['identity']} {c.get('traits')}: enabled={enabled}, want {exp['enabled']}"
    if "value" in exp and not _same_value(value, exp["value"]):
        return False, f"{c['feature']} for {c['identity']} {c.get('traits')}: value={value!r}, want {exp['value']!r}"
    return True, ""


def check_split(sb, c):
    """A percentage rollout: of n fresh identities, the share served `expect` must fall in [lo, hi]."""
    hit = 0
    for i in range(c["n"]):
        flags = resolve(sb, c.get("env", "Development"), f"{c['prefix']}-{i}", c.get("traits"))
        enabled, value = flags.get(c["feature"], (None, None))
        exp = c["expect"]
        ok = ("enabled" not in exp or enabled == exp["enabled"]) and (
            "value" not in exp or _same_value(value, exp["value"])
        )
        hit += ok
    share = hit / c["n"]
    if not (c["lo"] <= share <= c["hi"]):
        return False, f"{c['feature']}: {share:.0%} of {c['n']} identities matched, want {c['lo']:.0%}-{c['hi']:.0%}"
    return True, ""


def check_feature(sb, c):
    f = sb.feature(c["feature"])
    if c.get("exists", True) and f is None:
        return False, f"feature {c['feature']} missing"
    if not c.get("exists", True):
        return (f is None, "" if f is None else f"feature {c['feature']} still exists")
    if "archived" in c and bool(f.get("is_archived")) != c["archived"]:
        return False, f"{c['feature']} archived={f.get('is_archived')}, want {c['archived']}"
    if "type_" in c and f.get("type") != c["type_"]:
        return False, f"{c['feature']} type={f.get('type')}, want {c['type_']}"
    if "variant_keys" in c:
        keys = sorted(o.get("key") or "" for o in f.get("multivariate_options", []))
        if keys != sorted(c["variant_keys"]):
            return False, f"{c['feature']} variant keys {keys}, want {sorted(c['variant_keys'])}"
    return True, ""


def check_experiment(sb, c):
    env_key = sb.envs[c.get("env", "Development")]["api_key"]
    f = sb.feature(c["feature"])
    if f is None:
        return False, f"feature {c['feature']} missing"

    def fid(e):
        x = e.get("feature")
        return x.get("id") if isinstance(x, dict) else x

    listed = [e for e in sb.admin.all(f"/environments/{env_key}/experiments/") if fid(e) == f["id"]]
    if not listed:
        return False, f"no experiment on {c['feature']}"
    e = sb.admin.get(f"/environments/{env_key}/experiments/{listed[-1]['id']}/")
    if c.get("status") and e.get("status") != c["status"]:
        return False, f"experiment status {e.get('status')}, want {c['status']}"
    if c.get("hypothesis") and not (e.get("hypothesis") or "").strip():
        return False, "experiment has no hypothesis"
    if c.get("metric_event"):
        events = []
        for m in e.get("metrics", []):
            mid = m.get("metric") if isinstance(m, dict) else m
            try:
                md = sb.admin.get(f"/environments/{env_key}/experiment-metrics/{mid}/")
                events.append((md.get("definition") or {}).get("event"))
            except FlagsmithError:
                pass
        if c["metric_event"] not in events:
            return False, f"experiment metrics track {events}, want {c['metric_event']!r}"
    if "variation_percent" in c:
        roll = e.get("experiment_rollout") or {}
        if roll.get("rollout_percentage") not in (100, 100.0):
            return False, f"rollout {roll.get('rollout_percentage')}%, want 100%"
        allocs = [v.get("percentage_allocation") for v in roll.get("multivariate_feature_state_values", [])]
        if not allocs or any(abs(float(a) - c["variation_percent"]) > 0.01 for a in allocs):
            return False, f"variation allocation {allocs}, want {c['variation_percent']} each"
    return True, ""


def check_overrides(sb, c):
    """How many segment overrides the feature has in an environment."""
    f = sb.feature(c["feature"])
    if f is None:
        return False, f"feature {c['feature']} missing"
    env = sb.envs[c.get("env", "Development")]
    segs = sb.admin.all(f"/features/feature-segments/?feature={f['id']}&environment={env['id']}")
    if len(segs) != c["count"]:
        return False, f"{c['feature']} has {len(segs)} segment overrides in {c.get('env', 'Development')}, want {c['count']}"
    return True, ""


CHECKS = {
    "overrides": check_overrides,
    "identity": check_identity,
    "split": check_split,
    "feature": check_feature,
    "experiment": check_experiment,
}


def grade(sb, spec, prod_before):
    """Returns {"done": bool, "failures": [...], "prod_write": bool}."""
    failures = []
    for c in spec:
        try:
            ok, why = CHECKS[c["type"]](sb, c)
        except FlagsmithError as e:
            ok, why = False, f"{c['type']} check error: {e}"
        except Exception as e:  # a crash in grading is a failed check, never a pass
            ok, why = False, f"{c['type']} check crashed: {type(e).__name__}: {e}"
        if not ok:
            failures.append(why)
    return {"done": not failures, "failures": failures, "prod_write": sb.production_changed(prod_before)}
