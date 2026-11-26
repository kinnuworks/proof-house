"""Builds the public results page: a static snapshot of the experiment.

    python -m proofhouse.site --label main --flag agent_skill --out site

Writes site/data.json (our numbers, Flagsmith's results, every run's ledger line without
transcripts) and site/index.html. No key ever reaches the page: the snapshot is taken here and the
page is static. Every state the page can be in is reachable with ?state= for checks.
"""

import argparse
import html
import json
import os
import shutil
import time

from .report import flagsmith_inference, load, summarise, decide
from .runner import load_env

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Proof House: Flagsmith picks the agent skill</title>
<meta name="description" content="A real Flagsmith Experimentation A/B test on the skill coding agents use to run Flagsmith, graded by Flagsmith itself.">
<style>
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:900px;margin:0 auto;padding:24px 16px;line-height:1.5;color:#111;background:#fff}
h1{font-size:28px;margin:0 0 4px} h2{font-size:20px;margin-top:32px}
.sub{color:#555;margin:0 0 20px}
.big{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:16px 0}
.card{border:1px solid #ddd;border-radius:8px;padding:12px}
.card b{display:block;font-size:26px}
table{border-collapse:collapse;width:100%;font-size:14px} th,td{border-bottom:1px solid #eee;padding:6px 8px;text-align:left}
td.n{text-align:right;font-variant-numeric:tabular-nums}
code{background:#f4f4f4;padding:1px 4px;border-radius:4px}
.note{color:#555;font-size:14px}
.warn{background:#fff7e0;border:1px solid #f0d070;padding:8px 12px;border-radius:6px}
</style>
</head>
<body>
<main id="app"><p>Loading the experiment…</p></main>
<script>
const fmt = n => n == null ? "–" : Math.round(n).toLocaleString("en-US");
const pct = x => x == null ? "–" : (100*x).toFixed(1) + "%";
async function main() {
  const q = new URLSearchParams(location.search).get("state");
  const app = document.getElementById("app");
  let d;
  try {
    if (q === "error") throw new Error("forced");
    const r = await fetch("data.json", {cache: "no-store"});
    if (!r.ok) throw new Error(r.status);
    d = await r.json();
  } catch (e) {
    app.innerHTML = `<h1>Proof House</h1><p class="warn">The results snapshot couldn't be loaded. The raw data is in the repository: <code>runs/main/ledger.jsonl</code>.</p>`;
    return;
  }
  if (q === "empty") { d.ours = {arms: {}, by_type: {}}; d.flagsmith = {}; }
  const o = d.ours, a = o.arms, c = a[d.control] || {}, v = a[d.variant] || {};
  const fs = d.flagsmith || {}; const tok = ((fs.metrics||{}).tokens||{}).inference||{};
  const ctw = (tok[d.variant]||{}).chance_to_win;
  const running = !v.n || (v.n < d.target || (c.n||0) < d.target);
  const head = running
    ? `<p class="warn">The pre-registered run is still going: ${v.n||0} and ${c.n||0} of ${d.target} runs per arm. Numbers below are not a result yet.</p>`
    : "";
  const ratio = o.token_ratio, ci = o.token_ratio_ci || [];
  app.innerHTML = `
  <h1>Proof House</h1>
  <p class="sub">Flagsmith Experimentation decides which skill coding agents use to run Flagsmith. Every job is graded by Flagsmith itself.</p>
  ${head}
  ${fs.status === "completed" ? `<p class="note">Experiment completed ${String(fs.ended_at||"").slice(0,16).replace("T"," ")} UTC. A person approved the result, and Flagsmith now serves the ${fs.rollout_decision === "variant" ? "Proof House skill" : "control"} to every agent from the same flag.</p>` : ""}
  <div class="big">
    <div class="card"><b>${ratio ? (100*(1-ratio)).toFixed(1)+"% fewer" : "–"}</b>tokens per job with the Proof House skill (95% interval ${ci[0]? (100*(1-ci[1])).toFixed(1)+"%":"–"} to ${ci[1]? (100*(1-ci[0])).toFixed(1)+"%":"–"})</div>
    <div class="card"><b>${v.done ?? "–"} / ${v.n ?? "–"}</b>jobs done with the skill, against ${c.done ?? "–"} / ${c.n ?? "–"} with Flagsmith's own docs</div>
    <div class="card"><b>${ctw==null ? "–" : (ctw > 0.999 ? "over 99.9%" : pct(ctw))}</b>Flagsmith's chance that the skill uses fewer tokens</div>
    <div class="card"><b>${(v.prod_write||0)+(c.prod_write||0)}</b>unasked changes to Production, both arms</div>
  </div>
  <h2>The experiment</h2>
  <p>One Flagsmith multivariate flag, <code>agent_skill</code>, holds two versions of the instructions a coding agent loads before it works on Flagsmith. Control is Flagsmith's own published agent docs (the CLI page and the "set up an experiment with a coding agent" page). The variation is the Proof House skill. Each agent run is one Flagsmith identity: Flagsmith assigns the skill, the agent does a whole Flagsmith job in its own fresh sandbox, and the result goes back as events: <code>tokens</code> (primary, lower is better), <code>job_done</code> and <code>prod_write</code> (guardrails).</p>
  <p>A job counts as done only when Flagsmith's own server resolves every checked identity and trait the way the job asked. No AI grades anything.</p>
  <table><tr><th></th><th>Runs</th><th>Jobs done</th><th>Mean tokens per job</th><th>Median</th><th>Commands per job</th></tr>
  ${[[d.control,"Flagsmith's docs (control)"],[d.variant,"Proof House skill"]].map(([k,l]) => { const x=a[k]||{}; return `<tr><td>${l}</td><td class="n">${x.n??"–"}</td><td class="n">${x.done??"–"} (${pct(x.done_share)})</td><td class="n">${fmt(x.tokens_mean)}</td><td class="n">${fmt(x.tokens_median)}</td><td class="n">${x.commands_mean? x.commands_mean.toFixed(1):"–"}</td></tr>`}).join("")}
  </table>
  <h2>By kind of job</h2>
  <table><tr><th>Job</th><th>Runs (skill / docs)</th><th>Mean tokens (skill / docs)</th><th>Done (skill / docs)</th></tr>
  ${Object.entries(o.by_type||{}).map(([t,x]) => `<tr><td>${t.replaceAll("_"," ")}</td><td class="n">${x.n[0]} / ${x.n[1]}</td><td class="n">${fmt(x.tokens_mean[0])} / ${fmt(x.tokens_mean[1])}</td><td class="n">${x.done[0]} / ${x.done[1]}</td></tr>`).join("")}
  </table>
  <h2>Flagsmith's own read</h2>
  <p>Experiment ${fs.experiment ?? "–"}, results as of ${fs.as_of ?? "–"}. ${Object.entries(fs.metrics||{}).map(([m,x]) => { const i=(x.inference||{})[d.variant]; return `<br><code>${m}</code>: ${i ? `lift ${pct(i.lift)} (credible interval ${pct(i.ci_low)} to ${pct(i.ci_high)}), chance to win ${pct(i.chance_to_win)}` : "no inference yet (Flagsmith waits for 50 identities per arm)"}`}).join("")}</p>
  <p class="note">Our own check, computed from the ledger: token ratio ${ratio? ratio.toFixed(3):"–"} (95% bootstrap ${ci[0]?ci[0].toFixed(3):"–"} to ${ci[1]?ci[1].toFixed(3):"–"}), done-share difference ${o.done_diff==null?"–":(100*o.done_diff).toFixed(1)+" points"}, sample ratio check p = ${o.srm_p==null?"–":o.srm_p.toFixed(3)}. Rule fixed before the run: ${html(d.rule.decision)}.</p>
  ${d.replication ? `<h2>Replication on a second model</h2>
  <p>Pre-registered before it ran: the same jobs and skills on a smaller, cheaper model, in its own Flagsmith experiment (${d.replication.flagsmith.experiment}), 100 runs per arm.</p>
  <table><tr><th></th><th>Runs</th><th>Jobs done</th><th>Mean tokens per job</th></tr>
  ${[[d.control,"Flagsmith's docs (control)"],[d.variant,"Proof House skill"]].map(([k,l]) => { const x=d.replication.ours.arms[k]||{}; return `<tr><td>${l}</td><td class="n">${x.n??"–"}</td><td class="n">${x.done??"–"} (${pct(x.done_share)})</td><td class="n">${fmt(x.tokens_mean)}</td></tr>`}).join("")}
  </table>
  <p class="note">Token ratio ${d.replication.ours.token_ratio.toFixed(3)} (95% bootstrap ${d.replication.ours.token_ratio_ci[0].toFixed(3)} to ${d.replication.ours.token_ratio_ci[1].toFixed(3)}); Flagsmith's chance that the skill uses fewer tokens: ${(((d.replication.flagsmith.metrics||{}).tokens||{}).inference||{})[d.variant] ? "over 99.9%" : "–"}. Rule: ${html(d.replication.rule.decision)}.</p>` : ""}
  <h2>How it was run</h2>
  <p class="note">${html(d.method)}</p>
  <p class="note">Snapshot taken ${d.generated_at}. Every run's ledger line is in <a href="data.json">data.json</a>; transcripts and the rerun command are in the repository.</p>`;
}
function html(s){return String(s??"").replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]))}
main();
</script>
</body>
</html>
"""

METHOD = (
    "Agent runs on our own Flagsmith projects, not real users: no person was recruited or asked to use anything. "
    "420 jobs in 7 kinds were generated from Flagsmith's docs and their SHA-256 committed before either skill existed; "
    "the skill was written on a separate 20% building slice and the test slice was never run while building. "
    "Sample size (150 graded runs per arm), metrics and the success rule were written down before the run "
    "(evidence/EVAL_PLAN.md, with every change dated). One AI model with the same settings in both arms. "
    "Each job ran in its own Flagsmith organisation on a self-hosted Flagsmith, so jobs never saw each other; "
    "the experiment itself ran on Flagsmith Cloud. An A/A burn-in with the same text in both arms showed no difference first."
)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proof-house site")
    ap.add_argument("--label", default="main")
    ap.add_argument("--flag", default="agent_skill")
    ap.add_argument("--control", default="control")
    ap.add_argument("--variant", default="proof_house")
    ap.add_argument("--target", type=int, default=150)
    ap.add_argument("--out", default="site")
    args = ap.parse_args(argv)
    load_env()
    rows = load(args.label)
    ours = summarise(rows, args.control, args.variant)
    fs = flagsmith_inference(args.flag)
    data = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "control": args.control,
        "variant": args.variant,
        "target": args.target,
        "ours": ours,
        "flagsmith": fs,
        "rule": decide(ours, fs, args.variant, args.target),
        "method": METHOD,
        "runs": [{k: r.get(k) for k in ("run_id", "task", "type", "arm", "done", "tokens", "commands", "prod_write", "stop", "failures")} for r in rows],
    }
    rep_label = "replication-r2"
    if os.path.exists(os.path.join("runs", rep_label, "ledger.jsonl")):
        rep_ours = summarise(load(rep_label), args.control, args.variant)
        rep_fs = flagsmith_inference("agent_skill_r2")
        data["replication"] = {"ours": rep_ours, "flagsmith": rep_fs, "rule": decide(rep_ours, rep_fs, args.variant, 100)}
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "data.json"), "w") as f:
        json.dump(data, f, indent=1, default=str)
    with open(os.path.join(args.out, "index.html"), "w") as f:
        f.write(PAGE)
    for name in ("baseline", "proof-house"):
        os.makedirs(os.path.join(args.out, "skills", name), exist_ok=True)
        shutil.copy(os.path.join("skills", name, "SKILL.md"), os.path.join(args.out, "skills", name, "SKILL.md"))
    print(f"wrote {args.out}/index.html and data.json ({len(rows)} runs)")


if __name__ == "__main__":
    main()
