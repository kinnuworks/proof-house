# Proof House

![Proof House: A/B test your agent's skill with Flagsmith. 75.5% fewer tokens per job, every agent run drawn as a dot.](media/readme-hero.png)

Proof House runs a real Flagsmith Experimentation A/B test on the skill file coding agents load before they work on Flagsmith, and ships the winning skill to every agent through the same flag.

It needs Flagsmith because the skill text is the flag's value. Experimentation assigns each agent run a version, collects the run's events and decides which version wins, and completing the experiment with a rollout is how the better skill reaches agents.

What's unusual is that Flagsmith plays every part. The skill under test teaches agents to operate Flagsmith. Each agent's job is graded by a Flagsmith server reading back the state the agent left. Experimentation picks the winner, and a flag rollout ships it. No AI judge and no hand-written score sit anywhere in the loop, and every later change to the skill goes through the same test in a pull-request check before it can ship.

**Use it tomorrow, three ways:** give your agent the winning skill with one command (below); put your own skill or prompt against it on the same graded jobs with `proof-house duel`; or copy [`.github/workflows/skill-duel.yml`](.github/workflows/skill-duel.yml) so every pull request that edits your skill gets the duel's verdict as a comment ([an example that caught a worse skill](https://github.com/kinnuworks/proof-house/pull/1)).

![The live results page: all 321 agent runs land in the order they ran, higher meaning more tokens. Runs with Flagsmith's docs sit high; runs with the Proof House skill stay near the floor. Then the rollout line appears.](media/core-loop.gif)

**Demo video (2:36):** https://youtu.be/nERsUfKruus

**Live results:** https://proof-house-roan.vercel.app

In one line: on 321 agent runs decided by a Flagsmith experiment, the Proof House skill did Flagsmith jobs with 75.5% fewer tokens than Flagsmith's own agent docs, and finished more of them.

**Try it in 30 seconds:** open the live results page above and scroll to "Live from Flagsmith": the page asks the `agent_skill` flag, as a new identity, which skill it ships today, and shows the answer. To give your own coding agent that skill, ask the flag from a terminal (this uses the experiment environment's public client key, which Flagsmith designs to be shared, and needs `jq`):

```bash
mkdir -p ~/.claude/skills/flagsmith-jobs && curl -s https://edge.api.flagsmith.com/api/v1/identities/ -H 'X-Environment-Key: LksNETWK6WSQ8Totys2Lya' -H 'Content-Type: application/json' -d '{"identifier":"my-agent","transient":true}' | jq -r '.flags[] | select(.feature.name=="agent_skill") | .feature_state_value' > ~/.claude/skills/flagsmith-jobs/SKILL.md
```

That saves the winning skill under its Agent Skills name, `flagsmith-jobs`, in the skills folder your agent reads (change the path for yours). It's the same file as [`skills/proof-house/SKILL.md`](skills/proof-house/SKILL.md) (also at `skills/flagsmith-jobs/`, a link named after the skill as the Agent Skills spec expects). If we ever ship a better skill, it goes out as a new Flagsmith experiment and rollout, and the same command gets it.

**The demo run in the video** (Track 04's token count): job T0011, an AND/OR segment, done in 3 commands and 13,446 tokens with the skill; the same job with Flagsmith's docs took 8 commands and 84,528 tokens ([results](evidence/demo-run), [transcripts](evidence/transcripts/demo)). Over the 150 pre-registered runs the skill averaged 18,619 tokens per job.

**Hypothesis, written down before the run:** with the Proof House skill, coding agents use fewer tokens per Flagsmith job than with Flagsmith's own agent docs, without finishing fewer jobs and without changing Production when the job didn't ask for it ([`evidence/EVAL_PLAN.md`](evidence/EVAL_PLAN.md), every change dated).

## The result

![Flagsmith's own results page for experiment 794: Winner Probability over 99% confirmed, proof_house outperforming control by -75.5% on tokens, 321 enrolled, proof_house rolled out to everyone.](media/flagsmith/experiment-794-result.jpg)

Evidence, stated plainly: no real users yet; it was built for this hackathon. Instead: AI agent test sessions (automated, not people) on our own Flagsmith projects, with the sample size, metrics and success rule written down before the run, and an A/A burn-in first. Each one reruns from the repo with one command.

> Claim: with the Proof House skill, coding agents used 75.5% fewer tokens per Flagsmith job than with Flagsmith's own agent docs.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Data: 321 graded runs on the 332-job test slice of a 420-job bank (control 171, skill 150; jobs were assigned in order until both arms had 150, and Flagsmith's 50/50 split had given control 171 by then), 27 Nov 2026, one AI model with the same settings in both arms, Flagsmith experiment 794. Baseline: Flagsmith's published CLI and agent-setup docs as the agent's instructions, 76,081 tokens per job on average.
> Result: 18,619 tokens per job (ratio 0.245, 95% bootstrap interval 0.219 to 0.272). Flagsmith's own engine: lift -75.5%, credible interval -78.2% to -72.9%, chance to win over 99.9%.
> Rerun: `proof-house report --label main --no-flagsmith` reads the committed ledger and Flagsmith's saved read (site/data.json) and prints the rule's verdict, "skill wins", in about a minute; without `--no-flagsmith` it fetches Flagsmith's read live (needs `FLAGSMITH_API_KEY`). To repeat the whole run, set up a fresh flag, since `agent_skill` is completed and now serves the winner to everyone: `proof-house experiment setup --flag my_skill_test ... --start`, then `proof-house run --flag my_skill_test --arms control=skills/baseline/SKILL.md,proof_house=skills/proof-house/SKILL.md --slice test --target 150 --label my-rerun` (see "Run it"). Limits: agents, not people; one model in this run (a replication on a second model is below); the jobs were written by us from Flagsmith's docs and hashed before the skill existed.

> Claim: the skill also finished more jobs.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Data: the same 321 runs.
> Result: 146 of 150 jobs done with the skill against 152 of 171 with the docs, a difference of 8.4 points (95% interval 3.1 to 13.9). Flagsmith: chance to win 99.8%. Percentage rollouts made the biggest gap: 19 of 21 against 5 of 24.
> Limits: "jobs done" was a guardrail that had to not fall; the rise is a secondary result.

> Claim: the result holds on a second, smaller AI model.
> Evidence type: AI agent test sessions (automated, not people), not real users; a replication pre-registered before it ran.
> Data: 206 graded runs on the same test slice (control 100, skill 106), Flagsmith experiment 814.
> Result: 18,221 against 113,946 tokens per job, 84.0% fewer (ratio 0.160, 95% bootstrap interval 0.138 to 0.185); Flagsmith's chance to win over 99.9%. Jobs done: 106 of 106 against 97 of 100.
> Rerun: `proof-house report --label replication-r2 --flag agent_skill_r2 --target 100 --no-flagsmith`.

> Claim: neither arm changed Production when the job didn't ask for it.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Result: 0 of 150 and 0 of 171 runs wrote to the sandbox environment named Production.

Limits, in numbers: zero real users; two models from one provider; one 420-job bank written by us; one skill-arm run lost its network connection and counts as a failed job with 0 tokens, which makes the skill's mean about 0.7% lower than without it. The next real test is a model from another provider and a job bank written by someone else, with the same rule.

## Why it wins

An agent re-sends its instructions and everything it has read at every step, so a long instruction file and extra commands cost twice. From the same 321 runs (the ledger, plus every agent's transcript, sandbox keys removed, in [`evidence/transcripts/`](evidence/transcripts)):

| | Flagsmith's docs | Proof House skill |
|---|---|---|
| Commands per job | 7.1 | 4.4 |
| Seconds per job | 29.6 | 19.5 |
| Tokens re-read per job (instructions and output so far) | 74,937 | 17,960 |
| Instruction file | 14.5 KB | 5.2 KB |
| Runs that read `--help` pages ([transcripts](evidence/transcripts/main)) | 157 of 171 | 0 of 149 |

Flagsmith's docs explain everything the CLI can do, but not the exact command for each job, so agents went looking. The skill gives the commands for each kind of job, including the `flagsmith api` calls for experiments, which the CLI v2 has no commands for, and ends every job by checking the result with `flagsmith evaluate`.

## Test your own skill against it

Think your team's skill or prompt does Flagsmith jobs better? Put it up against the winner on the same jobs, graded the same way:

```bash
.venv/bin/proof-house duel --base skills/proof-house/SKILL.md --head path/to/your/SKILL.md --per-type 2
```

It runs two building-slice jobs of each of the seven kinds with each skill, each in its own Flagsmith sandbox, and prints jobs done and tokens per side (setup under "Run it" below). If yours looks better, run it as a Flagsmith experiment the way the main result was run, and let Flagsmith decide.

## What our runs turned up about Flagsmith

Notes for Flagsmith's team, from running 567 agent runs through three Flagsmith experiments (794, the replication 814 and the A/A burn-in 793) on Cloud, with every job on a self-hosted Flagsmith (image 2.295.2). Each one shaped how this project runs its test.

- **Checking results early calls winners between identical versions.** The statistics docs say looking at results early "doesn't inflate your error rate the way repeated p-value checks do". We ran Flagsmith's own `stats.py` from v2.295.0, unchanged, on simulated A/A experiments (both arms 10% conversion, 4,000 per row): checking as data came in produced a win-or-lose call in 23.2% of them at 300 per arm and 42.9% at 5,000 per arm, while one look at the end gave 4.7% win and 6.2% lose at 5,000 per arm ([`evidence/aa-peeking/`](evidence/aa-peeking)). That's why our plan fixed the sample size and allowed one look.
- **`srm_p_value` comes back null** in the experiment results (Flagsmith issue #9128), so we check the sample ratio ourselves (p = 0.24 for the main run).
- **A mean metric counts identities that were exposed but sent no event as 0.** A single test identity that reads the flag drags the mean down, so our runner sends `tokens` for every run, failed ones included, and never reads a live experiment flag by hand.
- **The CLI v2 has no experiment commands**, so agents set up and start experiments with raw `flagsmith api` calls. The Proof House skill spells those calls out, which is a big part of its token savings on experiment jobs.
- **Self-hosted with the Postgres warehouse, idle database connections build up** as environments with a warehouse connection are created. After about a day of sandbox jobs our instance hit Postgres's default 100 connections and answered 500s; [`bench/docker-compose.override.yml`](bench/docker-compose.override.yml) raises the limit.

## How it uses Flagsmith

- **A multivariate flag holds the skill.** `agent_skill`'s control value is Flagsmith's own agent docs and its `proof_house` variation is the Proof House skill, both byte for byte ([`proofhouse/experiment.py`](proofhouse/experiment.py)).
- **Experimentation decides.** Each agent run is one identity. `get_experiment_flag` returns the skill and records the exposure; `track_event` sends `tokens` (the primary metric, lower is better), `job_done` and `prod_write` (guardrails) for the same identity ([`proofhouse/runner.py`](proofhouse/runner.py)).
- **Flagsmith grades every job.** A job is done only when the Flagsmith server resolves every checked identity and trait the way the job asked ([`proofhouse/grade.py`](proofhouse/grade.py)). No AI grades anything.
- **The jobs run on self-hosted Flagsmith.** Each run gets its own organisation, project, Development and Production environments and CLI key, so runs never see each other ([`proofhouse/sandbox.py`](proofhouse/sandbox.py)). The agent works only through the Flagsmith CLI v2, including `flagsmith api` for experiments, which the CLI has no commands for.
- **The flag ships the skill.** The live page and the install command above ask Flagsmith's edge API for `agent_skill` as a new, transient identity and get whatever the rollout serves ([`proofhouse/site.py`](proofhouse/site.py)).
- **A person approves the rollout.** `proof-house experiment approve` shows the pre-registered rule's verdict and completes the experiment with the winner rolled out only when someone types the approval phrase (choose-the-rollout-on-complete, Flagsmith v2.295.0). `proof-house experiment install` writes whatever skill the flag now serves into an agent's skills folder. It happened on 27 Nov 2026: Flagsmith records experiment 794 as completed with the `proof_house` variant rolled out ([screenshot](media/flagsmith/experiment-794-result.jpg); `status`, `rollout_decision` and `ended_at` in [`site/data.json`](site/data.json)). The agents never touch anything a person relies on: each works in a throwaway sandbox organisation that is deleted after its job, and the one change to the real Flagsmith Cloud environment, the rollout, only a person can make.

## Check it yourself

- The live page and every run's ledger line: https://proof-house-roan.vercel.app and [`runs/main/ledger.jsonl`](runs/main/ledger.jsonl)
- The plan, committed before the run, with every change dated: [`evidence/EVAL_PLAN.md`](evidence/EVAL_PLAN.md)
- The pull-request check catching a regression in CI: [the demo pull request and its comment](https://github.com/kinnuworks/proof-house/pull/1)
- Flagsmith's own results pages, captured 28 Nov 2026: [experiment 794](media/flagsmith/experiment-794-result.jpg) ([analysis table](media/flagsmith/experiment-794-analysis.jpg)) and [the replication, 814](media/flagsmith/experiment-814-replication.jpg)
- The two skills under test: [`skills/baseline/SKILL.md`](skills/baseline/SKILL.md) and [`skills/proof-house/SKILL.md`](skills/proof-house/SKILL.md)

## What doesn't work yet

- The results page is a static snapshot, rebuilt with `proof-house site` and redeployed; it doesn't update live.
- The bank covers seven kinds of Flagsmith job. Jobs outside them (identity overrides, change requests, audit) aren't tested.
- The experiment ran on two models from one provider; other agents and models are untested.
- Every agent command passes a command filter and runs in an OS sandbox: `sandbox-exec` on macOS (writes only in the job folder, no network beyond localhost) and bubblewrap on Linux, including the pull-request Action (read-only system, project and home folders hidden, job folder writable; the network stays shared so the agent can reach the local Flagsmith). Where bubblewrap can't start, only the filter guards the agent. [`tests.yml`](.github/workflows/tests.yml) checks the Linux sandbox on every push.

## Run it

You need Python 3.10+, Docker, the Flagsmith CLI v2 (`brew install Flagsmith/tap/flagsmith`), a Flagsmith Cloud account and an Anthropic API key.

```bash
git clone https://github.com/kinnuworks/proof-house && cd proof-house
python3 -m venv .venv && .venv/bin/pip install -e .
cp .env.example .env.local        # then fill it in (see below)
curl -o docker-compose.yml https://raw.githubusercontent.com/Flagsmith/flagsmith/v2.295.0/docker-compose.yml
cp bench/docker-compose.override.yml .   # raises Postgres's connection limit for long runs
docker compose up -d              # the self-hosted sandbox at http://localhost:8000
.venv/bin/python bench/bootstrap.py   # first admin user; writes SANDBOX_URL and SANDBOX_TOKEN to .env.local
./check.sh                        # tests, and every job type's reference solution against the sandbox
```

`.env.local` needs: `SANDBOX_URL` and `SANDBOX_TOKEN` (an admin user's API token on the self-hosted Flagsmith), `FLAGSMITH_API_KEY` (Flagsmith Cloud; `FLAGSMITH_AUTH=Token` for a user API token or `Api-Key` for an organisation key), `FLAGSMITH_EXPERIMENT_ENV_KEY` and `FLAGSMITH_EXPERIMENT_PROJECT` (where the experiment runs) and `ANTHROPIC_API_KEY`.

Then:

```bash
.venv/bin/proof-house run --skill-file skills/proof-house/SKILL.md --slice build --limit 5 --label try
.venv/bin/proof-house experiment setup --flag my_skill_test --control skills/baseline/SKILL.md \
    --variant proof_house=skills/proof-house/SKILL.md --name "Proof House skill vs Flagsmith's agent docs" --start
.venv/bin/proof-house run --flag my_skill_test --arms control=skills/baseline/SKILL.md,proof_house=skills/proof-house/SKILL.md \
    --slice test --target 150 --label my-run
.venv/bin/proof-house report --label my-run --flag my_skill_test
.venv/bin/proof-house experiment approve --flag my_skill_test
```

`experiment setup` writes the pre-registered hypothesis into the Flagsmith experiment unless you pass `--hypothesis`. Use a new label for your own run: `runs/main` holds ours, and the runner skips jobs a ledger already has. The model is `PROOFHOUSE_MODEL` (`.env.example` sets the main run's model).

A run of the whole test slice takes about half an hour with 6 jobs at a time.

For a quick check of a skill change, `proof-house duel --base <old SKILL.md> --head <new SKILL.md>` runs two building-slice jobs of each type with each skill and prints jobs done and tokens per side. [`.github/workflows/skill-duel.yml`](.github/workflows/skill-duel.yml) does this on every pull request that edits the skill and comments the summary (it needs an `ANTHROPIC_API_KEY` repository secret). [A demo pull request](https://github.com/kinnuworks/proof-house/pull/1) swaps the skill for Flagsmith's docs: the Action ran both on 14 jobs in CI, commented 14/14 jobs at 19,659 tokens against 12/14 at 83,842, and failed the check. A duel only catches large changes; the decision itself is a Flagsmith experiment.

## How the jobs work

[`bench/tasks.py`](bench/tasks.py) generates 420 jobs in seven kinds taken from Flagsmith's docs: turn a flag on for a segment, give a segment a different value, a percentage rollout, an AND/OR segment, a kill switch, a release with an override removed, and setting up and starting an experiment. Each job has the instruction the agent gets, the state its project starts in, the checks the grader runs, and a reference solution; `bench/reference.py` proves every kind can be solved and that the unsolved state fails. A salted hash puts 20% of jobs in a building slice, where the skill was written, and 80% in a test slice that was never run while building.

## Licence

MIT. `skills/baseline/` is Flagsmith's documentation, unchanged, under Flagsmith's BSD-3-Clause licence.
