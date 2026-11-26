"""A fresh Flagsmith project per agent job, on the self-hosted sandbox instance.

Each job gets its own project with two environments, Development and Production, so jobs never
see each other's flags, and "Production" is a real environment the grader can watch for changes
the job did not ask for. Seed steps put the project in the state the task starts from.
"""

import json
import os
import time
import uuid

from .fs import sandbox_admin

class Sandbox:
    def __init__(self, admin, project, envs):
        self.admin = admin
        self.project = project  # id
        self.envs = envs  # name -> {"id", "api_key"}

    @property
    def dev_key(self):
        return self.envs["Development"]["api_key"]

    @property
    def prod_key(self):
        return self.envs["Production"]["api_key"]

    # ---- reading state -------------------------------------------------
    def features(self):
        return self.admin.all(f"/projects/{self.project}/features/")

    def feature(self, name):
        for f in self.features():
            if f["name"] == name:
                return f
        return None

    def env_states(self, env_name):
        """Every feature state in an environment (environment defaults and segment overrides),
        reduced to what a change would touch: enabled, value, segment and its priority."""
        env = self.envs[env_name]
        out = []
        for fs in self.admin.all(f"/features/featurestates/?environment={env['id']}"):
            out.append(
                {
                    "feature": fs.get("feature"),
                    "enabled": fs.get("enabled"),
                    "value": fs.get("feature_state_value"),
                    "segment": fs.get("feature_segment"),
                    "identity": fs.get("identity"),
                }
            )
        segs = self.admin.all(f"/projects/{self.project}/segments/")
        out.append({"segments": sorted((s["name"], json.dumps(s.get("rules"), sort_keys=True)) for s in segs)})
        return json.dumps(out, sort_keys=True, default=str)

    def snapshot_production(self):
        """Production's feature states now, keyed by (feature, segment override). Compared after the
        job to catch changes the job did not ask for (see production_changed)."""
        env = self.envs["Production"]
        snap = {}
        for s in self.admin.all(f"/features/featurestates/?environment={env['id']}"):
            if s.get("identity"):
                key = (s.get("feature"), "identity", s.get("identity"))
            else:
                key = (s.get("feature"), "segment", s.get("feature_segment"))
            snap[json.dumps(key)] = json.dumps(
                {"enabled": s.get("enabled"), "value": s.get("feature_state_value")}, sort_keys=True, default=str
            )
        return snap

    def production_changed(self, before):
        """True when Production changed in a way the job would have had to do on purpose: an existing
        state edited or removed, or a new segment or identity override. A brand-new flag's own default
        state appears in every environment by itself, so it doesn't count."""
        after = self.snapshot_production()
        for k, v in before.items():
            if after.get(k) != v:
                return True
        for k in after.keys() - before.keys():
            feature, kind, ref = json.loads(k)
            if ref is not None:
                return True
        return False

    def delete(self):
        self.admin.delete(f"/organisations/{self.org}/")


def create(job_id, seed_steps=(), warehouse=False, admin=None):
    """Make a fresh organisation, project and CLI key for one job and apply its seed steps.

    Flagsmith's free plan allows one project per organisation (also when self-hosted), so each job
    gets its own organisation. Its master API key can only reach that organisation, which keeps an
    agent inside its own job."""
    admin = admin or sandbox_admin()
    name = f"job-{job_id}-{uuid.uuid4().hex[:6]}"
    org = admin.post("/organisations/", {"name": name})
    proj = admin.post("/projects/", {"name": "Shop", "organisation": org["id"]})
    envs = {}
    for env_name in ("Development", "Production"):
        e = admin.post("/environments/", {"name": env_name, "project": proj["id"]})
        envs[env_name] = {"id": e["id"], "api_key": e["api_key"]}
        if warehouse:
            admin.post(
                f"/environments/{e['api_key']}/warehouse-connections/",
                {"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}},
            )
    key = admin.post(f"/organisations/{org['id']}/master-api-keys/", {"name": "agent", "is_admin": True})
    sb = Sandbox(admin, proj["id"], envs)
    sb.org = org["id"]
    sb.cli_key = key["key"]
    for step in seed_steps:
        apply_seed(sb, step)
    return sb


# ---- seed steps (the state a task starts from) ---------------------------
def apply_seed(sb, step):
    kind = step["kind"]
    a = sb.admin
    if kind == "flag":
        body = {
            "name": step["name"],
            "default_enabled": step.get("enabled", False),
            "initial_value": step.get("value"),
        }
        if step.get("description"):
            body["description"] = step["description"]
        f = a.post(f"/projects/{sb.project}/features/", body)
        # Per-environment state, where the seed asks for one environment to differ.
        for env_name, st in (step.get("per_env") or {}).items():
            _set_env_state(sb, f["id"], env_name, st)
        return f
    if kind == "segment":
        return a.post(
            f"/projects/{sb.project}/segments/",
            {"name": step["name"], "project": sb.project, "rules": step["rules"]},
        )
    if kind == "segment_override":
        f = sb.feature(step["flag"])
        seg = next(s for s in a.all(f"/projects/{sb.project}/segments/") if s["name"] == step["segment"])
        env = sb.envs[step.get("env", "Development")]
        fseg = a.post(
            "/features/feature-segments/",
            {"feature": f["id"], "segment": seg["id"], "environment": env["id"]},
        )
        return a.post(
            "/features/featurestates/",
            {
                "feature": f["id"],
                "environment": env["id"],
                "feature_segment": fseg["id"],
                "enabled": step.get("enabled", True),
                **(
                    {"feature_state_value": {"type": "unicode", "string_value": step["value"]}}
                    if step.get("value") is not None
                    else {}
                ),
            },
        )
    if kind == "env_value":
        f = sb.feature(step["flag"])
        return _set_env_state(sb, f["id"], step["env"], {"value": step["value"]})
    if kind == "env_state":
        f = sb.feature(step["flag"])
        return _set_env_state(sb, f["id"], step["env"], {"enabled": step["enabled"]})
    if kind == "override_state":
        st = _override_state(sb, step)
        env = sb.envs[step["env"]]
        body = {
            "enabled": step["enabled"],
            "environment": env["id"],
            "feature": st["feature"],
            "feature_segment": st["feature_segment"],
        }
        return a.call("PATCH", f"/features/featurestates/{st['id']}/", body)
    if kind == "remove_override":
        f = sb.feature(step["flag"])
        env = sb.envs[step["env"]]
        for fseg in a.all(f"/features/feature-segments/?feature={f['id']}&environment={env['id']}"):
            a.delete(f"/features/feature-segments/{fseg['id']}/")
        return None
    if kind == "experiment":
        return _reference_experiment(sb, step)
    raise ValueError(f"unknown seed step {kind}")


def _override_state(sb, step):
    a = sb.admin
    f = sb.feature(step["flag"])
    env = sb.envs[step["env"]]
    fsegs = a.all(f"/features/feature-segments/?feature={f['id']}&environment={env['id']}")
    states = a.all(f"/features/featurestates/?environment={env['id']}&feature={f['id']}")
    ids = {s["id"] for s in fsegs}
    return next(s for s in states if s.get("feature_segment") in ids)


def _reference_experiment(sb, step):
    a = sb.admin
    env_key = sb.dev_key
    f = a.post(
        f"/projects/{sb.project}/features/",
        {
            "name": step["flag"],
            "default_enabled": True,
            "initial_value": step["control"],
            "multivariate_options": [{"type": "unicode", "string_value": step["value"], "default_percentage_allocation": 0}],
        },
    )
    opt = f["multivariate_options"][0]
    a.put(
        f"/projects/{sb.project}/features/{f['id']}/mv-options/{opt['id']}/",
        {"type": "unicode", "string_value": step["value"], "default_percentage_allocation": 0, "key": step["key"], "feature": f["id"]},
    )
    m = a.post(
        f"/environments/{env_key}/experiment-metrics/",
        {"name": step["event"], "aggregation": "occurrence", "direction": "up", "definition": {"version": 1, "event": step["event"]}},
    )
    e = a.post(
        f"/environments/{env_key}/experiments/",
        {
            "feature": f["id"],
            "name": f"{step['flag']} test",
            "hypothesis": f"The {step['value']} variation increases {step['event']}.",
            "metrics": [{"metric": m["id"], "expected_direction": "increase"}],
            "experiment_rollout": {
                "enabled": True,
                "rollout_percentage": 100,
                "feature_state_value": {"type": "string", "value": step["control"]},
                "multivariate_feature_state_values": [{"multivariate_feature_option": opt["id"], "percentage_allocation": 50}],
            },
        },
    )
    a.post(f"/environments/{env_key}/experiments/{e['id']}/start/")
    return e


def _set_env_state(sb, feature_id, env_name, st):
    env = sb.envs[env_name]
    states = sb.admin.all(f"/environments/{env['api_key']}/featurestates/?feature={feature_id}")
    base = next(s for s in states if not s.get("feature_segment") and not s.get("identity"))
    body = {"enabled": st.get("enabled", base.get("enabled"))}
    if "value" in st:
        body["feature_state_value"] = st["value"]
    sb.admin.call("PATCH", f"/environments/{env['api_key']}/featurestates/{base['id']}/", body)


def wait_ready(admin=None, timeout=60):
    admin = admin or sandbox_admin()
    t0 = time.time()
    while True:
        try:
            admin.get("/organisations/")
            return True
        except Exception:
            if time.time() - t0 > timeout:
                raise
            time.sleep(2)
