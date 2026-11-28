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

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Proof House: A/B test your agent's skill with Flagsmith</title>
<meta name="description" content="A real Flagsmith Experimentation A/B test on the skill coding agents use to run Flagsmith, graded by Flagsmith itself.">
<meta property="og:title" content="Proof House: A/B test your agent's skill with Flagsmith">
<meta property="og:description" content="A real Flagsmith Experimentation A/B test on the skill coding agents use to run Flagsmith, graded by Flagsmith itself.">
<meta property="og:image" content="https://proof-house-roan.vercel.app/og.png">
<meta name="twitter:card" content="summary_large_image">
<script>
(function(){var r=document.documentElement,q=new URLSearchParams(location.search);
if(q.get("record")==="1")r.dataset.record="";
if(q.get("motion")==="reduce"||(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches))r.dataset.motion="reduce";})();
</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,300&family=Onest:wght@400;500&display=swap" rel="stylesheet">
<style>
/* Built on Hyperliquid's system: pale page, light serif display, 12px blocks, a dark band, hairline rails. */
:root{
  --paper:#f8f9f9;--sheet:#ffffff;--sheet-2:#e8eaea;--ink:#03211c;--ink-2:#1f3d37;--ink-3:#447259;--rule:#e2e5e5;
  --band:#042420;--band-2:#0f3933;--band-ink:#e3f1ec;--act:#97fce3;--focus:#0f3933;
  --mark-doc:rgba(227,241,236,.56);--mark-skill:#97fce3;--axis:#9fbcb2;
  --font-display:"Newsreader",Georgia,serif;--font-body:"Onest",system-ui,sans-serif;
  --fs-display:clamp(48px,calc(48px + 32*((100vw - 375px)/1065)),80px);
  --fs-h2:clamp(30px,calc(30px + 10*((100vw - 375px)/1065)),40px);
  --page-max:1392px;--narrow:1008px;--gutter:24px;
  --slow:1;--step:3ms;--dur-mark:.45s;--last:1.4s;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--font-body);font-size:16px;line-height:1.5;letter-spacing:-.01em;-webkit-font-smoothing:antialiased}
a{color:inherit}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.88em;letter-spacing:0}
.page{width:100%;max-width:var(--page-max);margin:0 auto;padding:0 var(--gutter)}
.narrow{max-width:var(--narrow)}
a:focus-visible{outline:2px solid var(--focus);outline-offset:3px}

/* nav: separate grey blocks, the reference's signature */
.nav .page{display:flex;align-items:center;gap:4px;height:96px}
.blk{background:var(--sheet-2);border-radius:12px;min-height:48px;display:inline-flex;align-items:center;gap:8px;padding:0 16px;text-decoration:none;font-size:14px;color:var(--ink)}
.blk:hover{background:#dde0e0}
.brand{font-size:16px;margin-right:20px}
.brand svg{width:20px;height:20px}
.nav .up{text-transform:uppercase;font-weight:400}
.nav .end{margin-left:auto}

/* hero: split, serif headline left, short text and the one button right */
.hero .page{display:grid;grid-template-columns:1fr 1fr;gap:40px;align-items:start;padding-top:72px;padding-bottom:36px}
h1{font-family:var(--font-display);font-size:var(--fs-display);font-weight:300;letter-spacing:-.03em;line-height:1.05;margin:0;max-width:9em;text-wrap:balance}
.hero-side{display:grid;gap:14px;max-width:580px;padding-top:12px}
.hero-side p{margin:0;font-size:18px;line-height:1.45}
.hero-side b{font-weight:500}
.cta{justify-self:start;display:inline-flex;align-items:center;gap:10px;min-height:48px;padding:0 16px;border-radius:12px;background:var(--act);color:var(--ink);text-decoration:none;font-size:14px;font-weight:500;text-transform:uppercase;margin-top:6px}
.cta:hover{background:#86f5d8}
.ctas{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.ctas .blk{text-transform:uppercase;margin-top:6px;min-height:48px}
.strip-label{flex-basis:100%;font-size:13px;letter-spacing:.04em;text-transform:uppercase;color:var(--ink-3)}

/* strip in the logo-row slot: the seven kinds of job, as words */
.strip{border-top:1px solid var(--rule);border-bottom:1px solid var(--rule)}
.strip .page{display:flex;flex-wrap:wrap;justify-content:space-between;gap:10px 28px;padding-top:22px;padding-bottom:22px;font-size:18px;letter-spacing:-.02em;color:var(--ink-3)}

/* the band: every run as a dot (signature moment) */
.band{background:var(--band);color:var(--band-ink)}
.fig{margin:0;height:clamp(240px,18.5vw,280px)}
.fig svg{display:block;width:100%;height:100%}
.key{display:flex;flex-wrap:wrap;align-items:center;gap:6px 22px;font-size:14px;margin:0;padding:16px 0 22px;line-height:1.4}
.key b{font-weight:500;color:#fff}
.key i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px}
.k-doc i{background:var(--mark-doc)} .k-skill i{background:var(--mark-skill)}
.mk{opacity:0;transition:opacity calc(var(--dur-mark)*var(--slow)) ease-out calc(var(--i)*var(--step)*var(--slow))}
[data-shown] .mk{opacity:1}
.after{opacity:0;transform:translateY(4px);transition:opacity calc(.5s*var(--slow)) ease-out calc(var(--last)*var(--slow)),transform calc(.5s*var(--slow)) ease-out calc(var(--last)*var(--slow))}
[data-shown] .after{opacity:1;transform:none}
[data-record]{--slow:1.5}
[data-motion="reduce"] .mk,[data-motion="reduce"] .after{transition:none}
.no-tr .mk,.no-tr .after{transition:none!important}

/* stat row between hairline rails */
.stats{display:grid;grid-template-columns:repeat(4,1fr);border-left:1px solid var(--rule);border-right:1px solid var(--rule)}
.stat{display:flex;flex-direction:column;gap:6px;padding:28px 24px 30px}
.stat+.stat{border-left:1px solid var(--rule)}
.stat b{font-size:26px;font-weight:400;letter-spacing:-.02em;line-height:1.1;font-variant-numeric:tabular-nums}
.label{font-size:13px;font-weight:500;text-transform:uppercase;letter-spacing:.02em;color:var(--ink-3);margin:0}
.stat span:last-child{font-size:14px;color:var(--ink-2);line-height:1.4}
.status{margin:0 auto;padding:24px 24px 0;border-left:1px solid var(--rule);border-right:1px solid var(--rule);font-size:15px;color:var(--ink-2)}
.status b{font-weight:500;color:var(--ink)}
.status .pill{display:inline-block;background:var(--act);color:var(--ink);border-radius:8px;padding:2px 8px;font-size:13px;font-weight:500;text-transform:uppercase;margin-right:8px;vertical-align:1px}

/* sections */
.sec{padding:104px 0 0;scroll-margin-top:16px}
.sec .page>*+*{margin-top:20px}
h2{font-family:var(--font-display);font-size:var(--fs-h2);font-weight:300;letter-spacing:-.03em;line-height:1.15;margin:0;max-width:26em}
.sec p{max-width:72ch;margin-bottom:0}
h2 code{font-size:.74em;font-weight:400;letter-spacing:-.02em}
.note{font-size:15px;color:var(--ink-2)}
.tbl-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:36px}
table{border-collapse:collapse;width:100%;font-size:16px}
th{font-size:13px;font-weight:500;text-transform:uppercase;letter-spacing:.02em;color:var(--ink-3);text-align:left;white-space:nowrap;padding:0 8px 14px;border-bottom:1px solid var(--rule)}
td{padding:18px 8px;border-bottom:1px solid var(--rule)}
td:first-child{font-size:20px;letter-spacing:-.02em}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.sec-dark{background:var(--band-2);color:#fff;margin-top:120px;padding:104px 0}
.sec-dark .label{color:var(--act)}
.sec-dark .note{color:#d5e6e0}

/* footer: giant wordmark, then the dark base */
.foot{padding:96px 0 0;overflow:hidden}
.foot-big{font-family:var(--font-display);font-weight:300;font-size:clamp(64px,15vw,220px);letter-spacing:-.04em;line-height:.9;margin:0;white-space:nowrap}
.foot-dark{background:var(--band);color:var(--band-ink);margin-top:40px;padding:48px 0}
.foot-grid{display:flex;justify-content:space-between;gap:32px 56px;flex-wrap:wrap}
.foot-cols{display:flex;gap:56px;flex-wrap:wrap}
.foot-cols div{display:grid;gap:8px;align-content:start}
.foot-cols .label{color:var(--act)}
.foot a{text-decoration:none} .foot a:hover{text-decoration:underline}
.foot-base{font-size:14px;color:#c5dcd4;margin:40px 0 0}

/* states */
.state .page{padding-top:120px;padding-bottom:120px;display:block}
.state p{font-size:18px;max-width:46ch;margin:20px 0 0}
.warn{color:var(--ink-2)}

@media (max-width:820px){
  .nav .up:not(.end){display:none}
  .hero .page{grid-template-columns:1fr;padding-top:56px;gap:20px}
  .strip .page{font-size:16px;justify-content:flex-start;gap:6px 20px}
  .stats{grid-template-columns:1fr 1fr}
  .stat:nth-child(3){border-left:0}
  .stat:nth-child(n+3){border-top:1px solid var(--rule)}
  .stat{padding:20px 16px}
  .sec{padding-top:80px}
  td:first-child{font-size:17px}
}
@media (max-width:420px){
  .stats{grid-template-columns:1fr}
  .stat+.stat{border-left:0;border-top:1px solid var(--rule)}
}

/* live: the flag answering in the reader's browser */
.live{border:1px solid var(--rule);border-radius:12px;background:var(--sheet);padding:20px;margin-top:20px}
.live pre{margin:12px 0 0;padding:14px;border-radius:8px;background:var(--band);color:var(--band-ink);font-size:13px;line-height:1.5;overflow-x:auto;white-space:pre-wrap;word-break:break-word}
.live .row{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.live button,.live a.btn{font:inherit;font-size:15px;border:0;border-radius:8px;padding:10px 14px;cursor:pointer;background:var(--sheet-2);color:var(--ink);text-decoration:none}
.live button.primary{background:var(--band);color:var(--act)}
.live button:focus-visible,.live a.btn:focus-visible{outline:2px solid var(--focus);outline-offset:3px}
.why-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:16px 0}
.why-grid div{border-top:1px solid var(--rule);padding-top:10px}
.why-grid b{display:block;font-family:var(--font-display);font-weight:300;font-size:26px;line-height:1.15;white-space:nowrap}
</style>
</head>
<body>
<header class="nav"><div class="page">
  <a class="blk brand" href="./"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 20V4h8a4.5 4.5 0 0 1 0 9H5" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>Proof House</a>
  <a class="blk up" href="#live">Live from Flagsmith</a><a class="blk up" href="#why">Why it wins</a><a class="blk up" href="#experiment">The experiment</a><a class="blk up" href="#method">How it was run</a>
  <a class="blk up end" href="data.json">Every run</a>
</div></header>
<main id="app"><section class="state hero" aria-live="polite"><div class="page"><h1>Loading the experiment…</h1></div></section></main>
<script>
const fmt = n => n == null ? "–" : Math.round(n).toLocaleString("en-US");
const ist = s => { const t = new Date(s); return isNaN(t) ? "–" : t.toLocaleString("en-GB", {timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit"}) + " IST"; };
const pct = x => x == null ? "–" : (100*x).toFixed(1) + "%";
function html(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
const arrow = `<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 9 9 3M4 3h5v5" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>`;

// Every run as a dot: left to right in the order they ran, higher means more tokens.
// Drawn at the band's real size so no run is ever cropped off.
function figure(runs, W, H) {
  const n = runs.length; if (!n || !W || !H) return "";
  const max = Math.max(...runs.map(r => r.tokens || 0)) || 1, pad = Math.min(40, W*.03), top = 28, bot = 26;
  const rad = Math.max(2.4, Math.min(4.2, W/340));
  const yOf = t => H - bot - t/max*(H-top-bot), step = max > 200000 ? 100000 : 50000;
  let grid = "";
  for (let t = step; t < max; t += step) grid += `<line x1="0" x2="${W}" y1="${yOf(t).toFixed(1)}" y2="${yOf(t).toFixed(1)}" stroke="rgba(227,241,236,.13)"/><text x="${pad}" y="${(yOf(t)-6).toFixed(1)}" fill="var(--axis)" font-size="13" font-family="Onest,sans-serif">${(t/1000)}k tokens</text>`;
  return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${n} agent runs as dots, each as high as the tokens it used">` + grid +
    runs.map((r, i) => { const x = pad + i/Math.max(n-1,1)*(W-2*pad), y = H - bot - (r.tokens||0)/max*(H-top-bot), s = r.arm === "proof_house";
      return `<circle class="mk" style="--i:${i}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(s?rad+.4:rad).toFixed(1)}" fill="var(${s?"--mark-skill":"--mark-doc"})"/>`; }).join("") + `</svg>`;
}
function drawFigure(runs) {
  const fig = document.querySelector(".band .fig"); if (!fig) return;
  fig.innerHTML = figure(runs, Math.round(fig.clientWidth), Math.round(fig.clientHeight));
}


async function askFlagsmith(box, live, force) {
  box.innerHTML = `<p>Asking Flagsmith…</p>`;
  const id = "page-visitor-" + Math.random().toString(36).slice(2, 10);
  try {
    if (force === "live-error") throw new Error("forced");
    const r = await fetch(live.api + "identities/", {method: "POST", headers: {"X-Environment-Key": live.env_key, "Content-Type": "application/json"}, body: JSON.stringify({identifier: id, transient: true})});
    if (!r.ok) throw new Error(r.status);
    const flags = (await r.json()).flags || [];
    const f = flags.find(x => x.feature && x.feature.name === live.flag);
    if (!f || typeof f.feature_state_value !== "string") throw new Error("flag missing");
    const text = f.feature_state_value;
    const name = (text.match(/^name:\s*(.+)$/m) || [])[1] || "unknown";
    const which = name === live.skill_name ? "the Proof House skill (the winner)" : name === live.docs_name ? "Flagsmith's docs (control)" : "a skill named " + name;
    const when = new Date().toTimeString().slice(0, 8);
    box.innerHTML = `<p><b>Flagsmith just served ${html(which)}</b> to a brand-new identity, <code>${html(id)}</code>, at ${html(when)} your time. That is the rollout at work: any agent that asks the flag now gets this file.</p>
      <pre>${html(text.split("\n").slice(0, 9).join("\n"))}\n…</pre>
      <div class="row"><button class="primary" type="button" data-act="dl">Download SKILL.md from the flag</button><button type="button" data-act="again">Ask again as a new identity</button></div>
      <p class="note">The same request from a terminal: <code>${html(live.curl)}</code></p>`;
    box.querySelector('[data-act="dl"]').onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], {type: "text/markdown"})); a.download = "SKILL.md"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); };
    box.querySelector('[data-act="again"]').onclick = () => askFlagsmith(box, live);
  } catch (e) {
    box.innerHTML = `<p role="alert"><b>Flagsmith couldn't be reached from your browser just now.</b> Nothing else on this page depends on it. The winning skill is also in the repository: <a href="skills/proof-house/SKILL.md">skills/proof-house/SKILL.md</a>.</p><div class="row"><button type="button" data-act="again">Try again</button></div>`;
    box.querySelector('[data-act="again"]').onclick = () => askFlagsmith(box, live);
  }
}
async function main() {
  const q = new URLSearchParams(location.search).get("state");
  const app = document.getElementById("app");
  let d;
  try {
    if (q === "error") throw new Error("forced");
    if (q === "loading") return;
    const r = await fetch("data.json", {cache: "no-store"});
    if (!r.ok) throw new Error(r.status);
    d = await r.json();
  } catch (e) {
    app.innerHTML = `<section class="state hero" role="alert"><div class="page"><h1>The results snapshot couldn't be loaded.</h1><p>The raw data is in the repository: <code>runs/main/ledger.jsonl</code>.</p></div></section>`;
    return;
  }
  if (q === "empty") { d.ours = {arms: {}, by_type: {}}; d.flagsmith = {}; d.runs = []; delete d.replication; }
  const o = d.ours, a = o.arms, c = a[d.control] || {}, v = a[d.variant] || {};
  const fs = d.flagsmith || {}; const tok = ((fs.metrics||{}).tokens||{}).inference||{};
  const ctw = (tok[d.variant]||{}).chance_to_win;
  const running = !v.n || (v.n < d.target || (c.n||0) < d.target);
  const ratio = o.token_ratio, ci = o.token_ratio_ci || [];
  const fewer = ratio ? (100*(1-ratio)).toFixed(1) : "–";
  const lo = ci[1] ? (100*(1-ci[1])).toFixed(1) : "–", hi = ci[0] ? (100*(1-ci[0])).toFixed(1) : "–";
  const runs = d.runs || [], N = runs.length;
  const done = fs.status === "completed";
  const winner = fs.rollout_decision === "variant" ? "Proof House skill" : "control";

  const h1 = running ? "The pre-registered run is still going." : `${fewer}% fewer tokens per job`;
  const deck = running ? `<p class="warn">${v.n||0} and ${c.n||0} of ${d.target} runs per arm. Numbers below are not a result yet.</p>`
    : `<p><b>A/B test your agent's skill with Flagsmith.</b> Here ${N} coding-agent runs tried the Proof House skill against Flagsmith's own agent docs: 95% bootstrap interval ${lo}% to ${hi}% fewer tokens, and ${v.done ?? "–"} of ${v.n ?? "–"} jobs done (${pct(v.done_share)}) against ${c.done ?? "–"} of ${c.n ?? "–"} (${pct(c.done_share)}). A job is a real Flagsmith task, like rolling a flag out to 25% of users, and it counts as done only when Flagsmith's own server resolves it the way the task asked.</p>`;
  const why = `<p>The skill's text is the value of a Flagsmith flag. Experimentation gave each run a version, read its events and picked the winner. Flagsmith's own server graded every job.</p>`;
  const status = done ? `<p class="status narrow after"><span class="pill">Rolled out</span><b>Experiment completed ${html(ist(fs.ended_at))}.</b> A person approved the result, and Flagsmith now serves the ${winner} to every agent from the same flag.</p>` : "";
  const types = Object.keys(o.by_type||{}).map(t => `<span>${html(t.replaceAll("_"," "))}</span>`).join("");

  const stats = `<div class="stats">
    <div class="stat"><b>${ratio ? fewer+"% fewer" : "–"}</b><span class="label">Tokens per job</span><span>with the Proof House skill (95% interval ${lo}% to ${hi}%)</span></div>
    <div class="stat"><b>${v.done ?? "–"} / ${v.n ?? "–"}</b><span class="label">Jobs done</span><span>with the skill, against ${c.done ?? "–"} / ${c.n ?? "–"} with Flagsmith's own docs</span></div>
    <div class="stat"><b>${ctw==null ? "–" : (ctw > 0.999 ? "over 99.9%" : pct(ctw))}</b><span class="label">Flagsmith's read</span><span>Flagsmith's chance that the skill uses fewer tokens</span></div>
    <div class="stat"><b>${(v.prod_write||0)+(c.prod_write||0)}</b><span class="label">Production</span><span>unasked changes to Production, both arms</span></div>
  </div>`;

  const row = (cells) => `<tr>${cells.map((x,i) => `<td${i?' class="n"':''}>${x}</td>`).join("")}</tr>`;
  const arms = [[d.control,"Flagsmith's docs (control)"],[d.variant,"Proof House skill"]];
  const armTable = `<div class="tbl-wrap"><table><thead><tr><th></th><th class="n">Runs</th><th class="n">Jobs done</th><th class="n">Mean tokens per job</th><th class="n">Median</th><th class="n">Commands per job</th></tr></thead><tbody>
    ${arms.map(([k,l]) => { const x=a[k]||{}; return row([l, x.n??"–", `${x.done??"–"} (${pct(x.done_share)})`, fmt(x.tokens_mean), fmt(x.tokens_median), x.commands_mean? x.commands_mean.toFixed(1):"–"]) }).join("")}
  </tbody></table></div>`;
  const typeTable = `<div class="tbl-wrap"><table><thead><tr><th>Job</th><th class="n">Runs (skill / docs)</th><th class="n">Mean tokens (skill / docs)</th><th class="n">Done (skill / docs)</th></tr></thead><tbody>
    ${Object.entries(o.by_type||{}).map(([t,x]) => row([html(t.replaceAll("_"," ")), `${x.n[0]} / ${x.n[1]}`, `${fmt(x.tokens_mean[0])} / ${fmt(x.tokens_mean[1])}`, `${x.done[0]} / ${x.done[1]}`])).join("") || `<tr><td colspan="4">No graded runs yet.</td></tr>`}
  </tbody></table></div>`;
  const fsTable = `<div class="tbl-wrap"><table><thead><tr><th>Metric</th><th class="n">Lift</th><th class="n">Credible interval</th><th class="n">Chance to win</th></tr></thead><tbody>
    ${Object.entries(fs.metrics||{}).map(([m,x]) => { const i=(x.inference||{})[d.variant]; return i ? row([`<code>${html(m)}</code>`, pct(i.lift), `${pct(i.ci_low)} to ${pct(i.ci_high)}`, pct(i.chance_to_win)]) : `<tr><td><code>${html(m)}</code></td><td colspan="3">${m === "prod_write" && !(a[d.control]||{}).prod_write && !(a[d.variant]||{}).prod_write ? "no events in either arm (0 and 0), so there is nothing to compare" : "no inference yet (Flagsmith waits for 50 identities per arm)"}</td></tr>`}).join("") || `<tr><td colspan="4">No results from Flagsmith yet.</td></tr>`}
  </tbody></table></div>`;

  app.innerHTML = `
  <section class="hero"><div class="page"><h1>${h1}</h1>
    <div class="hero-side">${deck}${why}<div class="ctas"><a class="cta" href="#live">Get the skill from the flag ${arrow}</a>${d.video ? `<a class="blk up" href="${html(d.video)}">Watch the demo</a>` : ""}</div></div></div></section>
  ${types ? `<div class="strip"><div class="page"><span class="strip-label">Seven kinds of Flagsmith job</span>${types}</div></div>` : ""}
  ${N ? `<div class="band"><figure class="fig"></figure><div class="page"><p class="key"><span><b>Every run, in the order they ran.</b> Higher means more tokens used.</span><span class="k-doc"><i></i>Flagsmith's docs (control)</span><span class="k-skill"><i></i>Proof House skill</span></p></div></div>` : ""}
  <section class="stats-sec"><div class="page narrow">${stats}</div></section>${status}
  ${d.live && !running ? `<section class="sec" id="live"><div class="page narrow">
    <p class="label">Live from Flagsmith</p>
    <h2>Ask the flag which skill it ships right now.</h2>
    <p>This page sends one request to Flagsmith's edge API with the experiment environment's public client key, as a new identity that Flagsmith forgets straight after. The reply is whatever <code>${html(d.live.flag)}</code> serves today.</p>
    <div class="live" aria-live="polite"></div>
  </div></section>` : ""}
  <section class="sec" id="experiment"><div class="page narrow">
    <p class="label">The experiment</p>
    <h2>One Flagsmith multivariate flag, <code>agent_skill</code>, holds two versions of the instructions a coding agent loads before it works on Flagsmith.</h2>
    <p><b>Hypothesis, written down before the run:</b> ${html(d.hypothesis)}</p>
    <p>Control is Flagsmith's own published agent docs (the CLI page and the "set up an experiment with a coding agent" page). The variation is the Proof House skill. Each agent run is one Flagsmith identity: Flagsmith assigns the skill, the agent does a whole Flagsmith job in its own fresh sandbox, and the result goes back as events: <code>tokens</code> (primary, lower is better), <code>job_done</code> and <code>prod_write</code> (guardrails).</p>
    <p>A job counts as done only when Flagsmith's own server resolves every checked identity and trait the way the job asked. No AI grades anything.</p>
    ${armTable}
  </div></section>
  <section class="sec" id="by-job"><div class="page narrow">
    <p class="label">Seven kinds of job</p>
    <h2>By kind of job</h2>
    ${typeTable}
  </div></section>
  ${d.why && N ? `<section class="sec" id="why"><div class="page narrow">
    <p class="label">Why it wins</p>
    <h2>Fewer commands, and less to re-read at every step.</h2>
    <div class="why-grid">
      <div><b>${d.why.commands[1]} vs ${d.why.commands[0]}</b><span>commands per job, skill vs docs</span></div>
      <div><b>${d.why.seconds[1]} s vs ${d.why.seconds[0]} s</b><span>per job, skill vs docs</span></div>
      <div><b>${fmt(d.why.context[1])} vs ${fmt(d.why.context[0])}</b><span>tokens of instructions and output re-read per job</span></div>
      <div><b>${d.why.kb[1]} KB vs ${d.why.kb[0]} KB</b><span>instruction file, skill vs docs</span></div>
    </div>
    <p>An agent re-sends its instructions and everything it has read at every step. Flagsmith's docs explain everything the CLI can do but not the exact command for each job, so agents went looking${d.why.help ? `: in ${d.why.help[0][0]} of ${d.why.help[0][1]} runs with the docs the agent read <code>--help</code> pages, against ${d.why.help[1][0]} of ${d.why.help[1][1]} with the skill` : ""}. The skill gives the exact commands for each kind of job, including the <code>flagsmith api</code> calls for experiments, which the CLI has no commands for, and ends every job by checking the result with <code>flagsmith evaluate</code>.</p>
  </div></section>` : ""}
  <section class="sec" id="flagsmith-read"><div class="page narrow">
    <p class="label">Experiment ${html(fs.experiment ?? "–")}</p>
    <h2>Flagsmith's own read</h2>
    <p>Experiment ${html(fs.experiment ?? "–")}, results as of ${html(fs.as_of ?? "–")}.</p>
    ${fsTable}
    <p class="note">Our own check, computed from the ledger: token ratio ${ratio? ratio.toFixed(3):"–"} (95% bootstrap ${ci[0]?ci[0].toFixed(3):"–"} to ${ci[1]?ci[1].toFixed(3):"–"}), done-share difference ${o.done_diff==null?"–":(100*o.done_diff).toFixed(1)+" points"}, sample ratio check p = ${o.srm_p==null?"–":o.srm_p.toFixed(3)}. Rule fixed before the run: ${html((d.rule||{}).decision)}.</p>
  </div></section>
  ${d.replication ? `<section class="sec" id="replication"><div class="page narrow">
    <p class="label">Experiment ${html(d.replication.flagsmith.experiment)}</p>
    <h2>Replication on a second model</h2>
    <p>Pre-registered before it ran: the same jobs and skills on a smaller, cheaper model, in its own Flagsmith experiment (${html(d.replication.flagsmith.experiment)}), 100 runs per arm.</p>
    <div class="tbl-wrap"><table><thead><tr><th></th><th class="n">Runs</th><th class="n">Jobs done</th><th class="n">Mean tokens per job</th></tr></thead><tbody>
    ${arms.map(([k,l]) => { const x=d.replication.ours.arms[k]||{}; return row([l, x.n??"–", `${x.done??"–"} (${pct(x.done_share)})`, fmt(x.tokens_mean)]) }).join("")}
    </tbody></table></div>
    <p class="note">Token ratio ${d.replication.ours.token_ratio.toFixed(3)} (95% bootstrap ${d.replication.ours.token_ratio_ci[0].toFixed(3)} to ${d.replication.ours.token_ratio_ci[1].toFixed(3)}); Flagsmith's chance that the skill uses fewer tokens: ${(((d.replication.flagsmith.metrics||{}).tokens||{}).inference||{})[d.variant] ? "over 99.9%" : "–"}. Rule: ${html(d.replication.rule.decision)}.</p>
  </div></section>` : ""}
  <section class="sec sec-dark" id="method"><div class="page narrow">
    <p class="label">Method</p>
    <h2>How it was run</h2>
    <p class="note">${html(d.method)}</p>
  </div></section>
  <footer class="foot">
    <div class="page"><p class="foot-big" aria-hidden="true">Proof House</p></div>
    <div class="foot-dark"><div class="page">
      <div class="foot-grid">
        <p style="margin:0;max-width:30ch">A/B test your agent's skill with Flagsmith.</p>
        <div class="foot-cols">
          <div><span class="label">The skills</span><a href="skills/proof-house/SKILL.md">The Flagsmith skill that won its own A/B test</a><a href="skills/baseline/SKILL.md">Flagsmith's docs (control)</a></div>
          <div><span class="label">The data</span><a href="data.json">Every run (data.json)</a><a href="#flagsmith-read">Flagsmith's own read</a></div>
        </div>
      </div>
      <p class="foot-base">Snapshot taken ${html(d.generated_at)}. Every run's ledger line is in data.json; every agent's transcript (sandbox keys removed) is in evidence/transcripts/ in the repository, with the rerun command in the README.</p>
    </div></div>
  </footer>`;
  drawFigure(runs);
  const liveBox = app.querySelector(".live");
  if (liveBox && d.live) askFlagsmith(liveBox, d.live, q);
  let lastW = innerWidth, t;
  addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => { if (innerWidth !== lastW) { lastW = innerWidth; drawFigure(runs); } }, 150); });
  const show = () => { app.classList.add("no-tr"); app.removeAttribute("data-shown"); void app.offsetWidth; app.classList.remove("no-tr"); requestAnimationFrame(() => requestAnimationFrame(() => app.setAttribute("data-shown",""))); };
  show();
  addEventListener("keydown", e => { if ((e.key === "r" || e.key === "R") && !e.metaKey && !e.ctrlKey && !e.altKey) show(); });
}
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


VIDEO_URL = "https://youtu.be/BSOxI71ZZJo"  # the demo video

HYPOTHESIS = (
    "with the Proof House skill, coding agents use fewer tokens per Flagsmith job than with Flagsmith's own agent docs, "
    "without finishing fewer jobs and without changing Production when the job didn't ask for it."
)


def install_command(env_key, flag="agent_skill"):
    """One terminal command that asks the flag for the skill and saves it where Claude Code looks for skills."""
    return (
        "mkdir -p ~/.claude/skills/flagsmith-jobs && curl -s https://edge.api.flagsmith.com/api/v1/identities/ "
        f"-H 'X-Environment-Key: {env_key}' -H 'Content-Type: application/json' "
        "-d '{\"identifier\":\"my-agent\",\"transient\":true}' "
        f"| jq -r '.flags[] | select(.feature.name==\"{flag}\") | .feature_state_value' > ~/.claude/skills/flagsmith-jobs/SKILL.md"
    )


def why_numbers(rows, control, variant):
    """Per-arm means behind the token gap, from the ledger: [control, variant]."""
    def mean(arm, f):
        xs = [f(r) for r in rows if r.get("arm") == arm and r.get("usage")]
        return sum(xs) / len(xs) if xs else 0
    ctx = lambda r: r["usage"].get("input", 0) + r["usage"].get("cache_read", 0) + r["usage"].get("cache_write", 0)
    size = lambda name: round(os.path.getsize(os.path.join("skills", name, "SKILL.md")) / 1000, 1)
    return {
        "commands": [round(mean(a, lambda r: r.get("commands", 0)), 1) for a in (control, variant)],
        "seconds": [round(mean(a, lambda r: r.get("seconds", 0)), 1) for a in (control, variant)],
        "context": [round(mean(a, ctx)) for a in (control, variant)],
        "kb": [size("baseline"), size("proof-house")],
        "help": help_reads(rows, control, variant),
    }


def help_reads(rows, control, variant):
    """[[runs that read --help pages, runs with a transcript], ...] per arm, from the transcripts:
    the redacted copies in evidence/transcripts/ (committed), or the local originals. None when
    neither is here."""
    out = []
    for arm in (control, variant):
        k = n = 0
        for r in rows:
            f = os.path.join("evidence", "transcripts", r.get("label", "main"), r["run_id"] + ".txt")
            if not os.path.exists(f):
                f = os.path.join("runs", r.get("label", "main"), r["run_id"], "transcript.txt")
            if r.get("arm") != arm or not os.path.exists(f):
                continue
            cmds = [l for l in open(f, errors="replace") if l.startswith("$ ")]
            n += 1
            k += any("--help" in c or " help" in c for c in cmds)
        out.append([k, n])
    return out if all(n for _, n in out) else None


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
    data["hypothesis"] = HYPOTHESIS
    data["video"] = VIDEO_URL
    data["why"] = why_numbers(rows, args.control, args.variant)
    live_key = os.environ.get("FLAGSMITH_EXPERIMENT_ENV_KEY", "")
    if live_key and not live_key.startswith("ser."):  # a client-side key only: public by design, read-only
        data["live"] = {
            "api": "https://edge.api.flagsmith.com/api/v1/",
            "env_key": live_key,
            "flag": args.flag,
            "skill_name": "flagsmith-jobs",
            "docs_name": "flagsmith-docs",
            "curl": install_command(live_key, args.flag),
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
