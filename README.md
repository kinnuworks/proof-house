# Proof House

![Proof House: A/B test your agent's skill with Flagsmith. 75.5% fewer tokens per job, every agent run drawn as a dot.](media/readme-hero.png)

Proof House runs a real Flagsmith Experimentation A/B test on the skill file coding agents load before they work on Flagsmith, and ships the winning skill to every agent through the same flag.

It needs Flagsmith because the skill text is the flag's value. Experimentation assigns each agent run a version, collects the run's events and decides which version wins, and completing the experiment with a rollout is how the better skill reaches agents.

![The live results page: all 321 agent runs land in the order they ran, higher meaning more tokens. Runs with Flagsmith's docs sit high; runs with the Proof House skill stay near the floor. Then the rollout line appears.](media/core-loop.gif)

**Live results:** https://proof-house-roan.vercel.app

In one line: on 321 agent runs decided by a Flagsmith experiment, the Proof House skill did Flagsmith jobs with 75.5% fewer tokens than Flagsmith's own agent docs, and finished more of them.

**Try it in 30 seconds:** open the live results page above. To give your own coding agent the winning skill, copy [`skills/proof-house/SKILL.md`](skills/proof-house/SKILL.md) into its skills folder under the skill's name, `flagsmith-jobs` (for Claude Code: `~/.claude/skills/flagsmith-jobs/SKILL.md`; the Agent Skills spec wants the folder named after the skill).

## The result

Evidence, stated plainly: no real users yet; it was built for this hackathon. Instead: AI agent test sessions (automated, not people) on our own Flagsmith projects, with the sample size, metrics and success rule written down before the run, and an A/A burn-in first. Each one reruns from the repo with one command.

> Claim: with the Proof House skill, coding agents used 75.5% fewer tokens per Flagsmith job than with Flagsmith's own agent docs.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Data: 321 graded runs on the 332-job test slice of a 420-job bank (control 171, skill 150; jobs were assigned in order until both arms had 150, and Flagsmith's 50/50 split had given control 171 by then), 27 Nov 2026, one AI model with the same settings in both arms, Flagsmith experiment 794. Baseline: Flagsmith's published CLI and agent-setup docs as the agent's instructions, 76,081 tokens per job on average.
> Result: 18,619 tokens per job (ratio 0.245, 95% interval 0.219 to 0.272). Flagsmith's own engine: lift -75.5%, credible interval -78.2% to -72.9%, chance to win 100%.
> Rerun: `proof-house report --label main` reads the committed ledger; `proof-house run --flag agent_skill --slice test --target 150` repeats the whole run. Limits: agents, not people; one model in this run (a replication on a second model is below); the jobs were written by us from Flagsmith's docs and hashed before the skill existed.

> Claim: the skill also finished more jobs.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Data: the same 321 runs.
> Result: 146 of 150 jobs done with the skill against 152 of 171 with the docs, a difference of 8.4 points (95% interval 3.1 to 13.9). Flagsmith: chance to win 99.8%. Percentage rollouts made the biggest gap: 19 of 21 against 5 of 24.
> Limits: "jobs done" was a guardrail that had to not fall; the rise is a secondary result.

> Claim: the result holds on a second, smaller AI model.
> Evidence type: AI agent test sessions (automated, not people), not real users; a replication pre-registered before it ran.
> Data: 206 graded runs on the same test slice (control 100, skill 106), Flagsmith experiment 814.
> Result: 18,221 against 113,946 tokens per job, 84.0% fewer (ratio 0.160, 95% interval 0.138 to 0.185); Flagsmith's chance to win 100%. Jobs done: 106 of 106 against 97 of 100.
> Rerun: `proof-house report --label replication-r2 --flag agent_skill_r2 --target 100`.

> Claim: neither arm changed Production when the job didn't ask for it.
> Evidence type: AI agent test sessions (automated, not people), not real users.
> Result: 0 of 150 and 0 of 171 runs wrote to the sandbox environment named Production.

Limits, in numbers: zero real users; two models from one provider; one 420-job bank written by us; one skill-arm run lost its network connection and counts as a failed job with 0 tokens, which makes the skill's mean about 0.7% lower than without it. The next real test is a model from another provider and a job bank written by someone else, with the same rule.

## How it uses Flagsmith

- **A multivariate flag holds the skill.** `agent_skill`'s control value is Flagsmith's own agent docs and its `proof_house` variation is the Proof House skill, both byte for byte ([`proofhouse/experiment.py`](proofhouse/experiment.py)).
- **Experimentation decides.** Each agent run is one identity. `get_experiment_flag` returns the skill and records the exposure; `track_event` sends `tokens` (the primary metric, lower is better), `job_done` and `prod_write` (guardrails) for the same identity ([`proofhouse/runner.py`](proofhouse/runner.py)).
- **Flagsmith grades every job.** A job is done only when the Flagsmith server resolves every checked identity and trait the way the job asked ([`proofhouse/grade.py`](proofhouse/grade.py)). No AI grades anything.
- **The jobs run on self-hosted Flagsmith.** Each run gets its own organisation, project, Development and Production environments and CLI key, so runs never see each other ([`proofhouse/sandbox.py`](proofhouse/sandbox.py)). The agent works only through the Flagsmith CLI v2, including `flagsmith api` for experiments, which the CLI has no commands for.
- **A person approves the rollout.** `proof-house experiment approve` shows the pre-registered rule's verdict and completes the experiment with the winner rolled out only when someone types the approval phrase (choose-the-rollout-on-complete, Flagsmith v2.295.0). `proof-house experiment install` writes whatever skill the flag now serves into an agent's skills folder.

## Check it yourself

- The live page and every run's ledger line: https://proof-house-roan.vercel.app and [`runs/main/ledger.jsonl`](runs/main/ledger.jsonl)
- The plan, committed before the run, with every change dated: [`evidence/EVAL_PLAN.md`](evidence/EVAL_PLAN.md)
- The two skills under test: [`skills/baseline/SKILL.md`](skills/baseline/SKILL.md) and [`skills/proof-house/SKILL.md`](skills/proof-house/SKILL.md)

## What doesn't work yet

- The results page is a static snapshot, rebuilt with `proof-house site` and redeployed; it doesn't update live.
- The bank covers seven kinds of Flagsmith job. Jobs outside them (identity overrides, change requests, audit) aren't tested.
- The experiment ran on two models from one provider; other agents and models are untested.

## Run it

You need Python 3.10+, Docker, the Flagsmith CLI v2 (`brew install Flagsmith/tap/flagsmith`), a Flagsmith Cloud account and an Anthropic API key.

```bash
git clone https://github.com/kinnuworks/proof-house && cd proof-house
python3 -m venv .venv && .venv/bin/pip install -e .
cp .env.example .env.local        # then fill it in (see below)
curl -o docker-compose.yml https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose up -d              # the self-hosted sandbox at http://localhost:8000
./check.sh                        # tests, and every job type's reference solution against the sandbox
```

`.env.local` needs: `SANDBOX_URL` and `SANDBOX_TOKEN` (an admin user's API token on the self-hosted Flagsmith), `FLAGSMITH_API_KEY` (Flagsmith Cloud; `FLAGSMITH_AUTH=Token` for a user API token or `Api-Key` for an organisation key), `FLAGSMITH_EXPERIMENT_ENV_KEY` and `FLAGSMITH_EXPERIMENT_PROJECT` (where the experiment runs) and `ANTHROPIC_API_KEY`.

Then:

```bash
.venv/bin/proof-house run --skill-file skills/proof-house/SKILL.md --slice build --limit 5 --label try
.venv/bin/proof-house experiment setup --flag agent_skill --control skills/baseline/SKILL.md \
    --variant proof_house=skills/proof-house/SKILL.md --name "Proof House vs Flagsmith docs" --start
.venv/bin/proof-house run --flag agent_skill --arms control=skills/baseline/SKILL.md,proof_house=skills/proof-house/SKILL.md \
    --slice test --target 150 --label main
.venv/bin/proof-house report --label main
.venv/bin/proof-house experiment approve --flag agent_skill
```

A run of the whole test slice takes about half an hour with 6 jobs at a time.

For a quick check of a skill change, `proof-house duel --base <old SKILL.md> --head <new SKILL.md>` runs two building-slice jobs of each type with each skill and prints jobs done and tokens per side. [`.github/workflows/skill-duel.yml`](.github/workflows/skill-duel.yml) does this on every pull request that edits the skill and comments the summary (it needs an `ANTHROPIC_API_KEY` repository secret). A duel only catches large changes; the decision itself is a Flagsmith experiment.

## How the jobs work

[`bench/tasks.py`](bench/tasks.py) generates 420 jobs in seven kinds taken from Flagsmith's docs: turn a flag on for a segment, give a segment a different value, a percentage rollout, an AND/OR segment, a kill switch, a release with an override removed, and setting up and starting an experiment. Each job has the instruction the agent gets, the state its project starts in, the checks the grader runs, and a reference solution; `bench/reference.py` proves every kind can be solved and that the unsolved state fails. A salted hash puts 20% of jobs in a building slice, where the skill was written, and 80% in a test slice that was never run while building.

## Licence

MIT. `skills/baseline/` is Flagsmith's documentation, unchanged, under Flagsmith's BSD-3-Clause licence.
