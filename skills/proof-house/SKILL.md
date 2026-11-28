---
name: flagsmith-docs
description: Flagsmith's own published guidance for coding agents, unchanged - the Flagsmith CLI page and the "Set up an experiment with a coding agent" page. The control arm of the Proof House experiment.
license: BSD-3-Clause (Flagsmith)
---
# Flagsmith's published guidance for coding agents

The two pages below are copied unchanged from Flagsmith's documentation (github.com/Flagsmith/flagsmith, commit 98fa536f430053a5a7a49a59d72ffd742ca1a88e, docs/docs/integrating-with-flagsmith/CLI.md and docs/docs/experimentation/set-up-with-a-coding-agent.mdx), BSD-3-Clause, Copyright Flagsmith Ltd.

## Page 1: Flagsmith CLI

# Flagsmith CLI

The [Flagsmith CLI](https://github.com/Flagsmith/flagsmith-cli) lets you manage flags, segments, features, projects and
environments from your terminal, and evaluate flags the way an SDK would. This enables CI/CD, scripting, and development
workflows use cases.

:::info

Looking for the previous npm-based CLI (`@flagsmith/cli`)? Its documentation has moved to
[Legacy CLI](/integrating-with-flagsmith/legacy-cli), along with a
[migration guide](/integrating-with-flagsmith/legacy-cli#migrating-to-the-new-cli).

:::

## Installation

Install from Homebrew:

```bash
brew install Flagsmith/tap/flagsmith
```

Or with the install script:

```bash
curl -fsSL https://get.flagsmith.com | sh
```

This installs the binary to `$HOME/.local/bin` and adds it to your `PATH`.

On Windows:

```powershell
irm https://raw.githubusercontent.com/Flagsmith/flagsmith-cli/main/install.ps1 | iex
```

Via NPM:

```bash
npm install -g @flagsmith/cli
```

You can also install with Go, run it via Docker, or download a pre-built archive from
[GitHub Releases](https://github.com/Flagsmith/flagsmith-cli/releases). See the
[README](https://github.com/Flagsmith/flagsmith-cli#install) for all installation options.

## Quickstart

```bash
flagsmith init          # log in, pick a project + environment, write flagsmith.json
flagsmith flag list     # list the flags in the current environment
```

`flagsmith init` creates a `flagsmith.json` file in your current working directory with the project and environment you
selected. The file does not bear any sensitive information and is safe to check in to your repository so your teammates'
CLIs pick up your defaults.

## Usage

The CLI covers flags, segments, features, organisations, projects, environments, SDK-style flag evaluation, and raw API
access. A few examples:

```bash
flagsmith flag enable my_feature                 # toggle a flag in the current environment
flagsmith evaluate --identity some_user          # the flags an SDK would resolve for an identity
flagsmith eval --js > flags.json                 # the state a frontend SDK hydrates from
flagsmith environment document                   # output the local-evaluation environment document
flagsmith api /projects/                         # call any Flagsmith endpoint with the CLI's credentials
```

Common conventions:

- `--json` for machine-readable output; `--jq <expr>` to filter it.
- Static credentials: `FLAGSMITH_API_KEY` (Management API) or `FLAGSMITH_ENVIRONMENT_KEY` (SDK).
- Self-hosted: `--api-url` or `FLAGSMITH_API_URL`.

For the full command reference, see the [README](https://github.com/Flagsmith/flagsmith-cli#commands).

## Using the CLI in CI/CD

### GitHub Actions

Configure an
[OIDC trust relationship](/integrating-with-flagsmith/flagsmith-api-overview/management-api/authentication#oidc-trust-relationships)
for your repository, then use the [`Flagsmith/setup-cli`](https://github.com/Flagsmith/setup-cli) action:

<!-- prettier-ignore -->
```yaml
jobs:
  flagsmith:
    runs-on: ubuntu-latest
    permissions:
      id-token: write
      contents: read
    steps:
      - uses: actions/checkout@v7
      - uses: Flagsmith/setup-cli@v1
      - run: flagsmith flag list
```

The checkout step lets the CLI pick up the project and environment from the `flagsmith.json` file. Without one, select
them explicitly with `--project` and `--environment`.

### Other providers

If your CI provider supports OIDC, you can set up
[a generic trust relationship](/integrating-with-flagsmith/flagsmith-api-overview/management-api/authentication#other-oidc-providers)
for it.

Here are some of the CI providers that support OIDC:

- GitLab CI/CD
- Bitbucket Pipelines
- CircleCI
- Buildkite
- Azure DevOps Pipelines
- Semaphore
- Spacelift
- HCP Terraform / Terraform Enterprise
- Google Cloud Platform (Cloud Build, Cloud Run, Compute Engine)

### Static credentials

On CI systems that don't support OIDC, pass a static credential instead. Management commands expect a
`FLAGSMITH_API_KEY` variable (a
[Master API Key](/integrating-with-flagsmith/flagsmith-api-overview/management-api/authentication#generating-an-api-token)).

If you only need `flagsmith eval`, providing an environment key via `FLAGSMITH_ENVIRONMENT_KEY` variable containing a
[client-side](/integrating-with-flagsmith/flagsmith-api-overview/flags-api/authentication) or
[server-side](/integrating-with-flagsmith/sdks#server-side-sdks) environment key will suffice.

:::info

For self-hosted Flagsmith, the CLI expects static credentials scoped to your API host. For example, for
`https://flagsmith.corp-internal.io:8000`, the CLI will expect `FLAGSMITH_API_KEY_flagsmith_corp__internal_io_8000`.

:::

### Gating pipeline steps on a flag

`flagsmith eval <feature> --test` prints the flag's resolved state and exits non-zero when the flag is disabled, so a
pipeline can gate later steps on it.

In GitHub Actions:

```yaml
- run: flagsmith eval canary-deploys --test
- run: ./deploy.sh
```

Or in a shell script:

```bash
flagsmith eval canary-deploys --test && ./deploy.sh
```

## Page 2: Set up an experiment with a coding agent

# Set Up an Experiment with a Coding Agent

:::info Beta

Experimentation is in beta.

:::

Run the prompt below from your application's repository in [Claude Code](https://claude.com/claude-code), or any coding
agent that can run shell commands and edit code. It takes you from an idea to a running A/B test:

1. Asks what you want to test and what counts as success, and finds the matching places in your code.
2. Checks that your stack can send events.
3. Creates a [multivariate flag](/managing-flags/core-management) with a keyed variation, a
   [metric](/experimentation/create-metrics) and an [experiment](/experimentation/create-an-experiment).
4. Shows you the planned code changes and, once you confirm, adds the SDK calls that
   [record exposures and conversion events](/experimentation/run-an-experiment) and starts the experiment.
5. Optionally sends test traffic and refreshes the results, so you can see the experiment working within minutes.

No application to hand? The agent can build a small demo page or script instead.

## Prerequisites

- A Flagsmith instance with a [connected warehouse](/experimentation/connect-a-warehouse): either Flagsmith Cloud, or a
  local instance set up with the [local setup prompt](/getting-started/run-locally-with-a-coding-agent).
- An application using an SDK that supports experimentation: JavaScript or React (`@flagsmith/flagsmith` 12.4.0+),
  Python (`flagsmith` 6.3.0+), Java (`com.flagsmith:flagsmith-java-client` 8.2.0+), Node.js (`@flagsmith/nodejs`
  9.1.0+), Go (`flagsmith-go-client/v5` v5.3.0+) or Flutter (`flagsmith` 6.2.0+). See
  [Run an Experiment](/experimentation/run-an-experiment).
- The [Flagsmith CLI](/integrating-with-flagsmith/CLI) v2 or later. The agent installs it if it's missing.
- Claude Code or another coding agent.

## The prompt

```text title="Prompt: set up an experiment"
Help me run an A/B test in this codebase with Flagsmith Experimentation. Work step by step and verify each step.
If something fails, stop and show me the exact error; don't guess or work around it.

1. Ask me these questions first and wait for my answers:
   - What do you want to test? (For example, "the copy on the checkout button".) Find the component or file that
     renders it.
   - What counts as success? (For example, "a completed purchase".) Find where that happens in the code; the
     conversion event goes there.
   - Which Flagsmith are we using? Flagsmith Cloud, or a local instance (API and events URL http://localhost:8000)?
     For a local instance, ask me for the path to the `flagsmith.env` file the local setup wrote; it holds the CLI
     credentials.
   If there is no app to change, offer to build a tiny demo instead (a single HTML page or a script) that simulates
   users, so results show up within minutes.

2. Check the stack. Read https://docs.flagsmith.com/experimentation/run-an-experiment and follow its tab for this
   app's language from here on; it has the install, initialise, exposure and conversion code for each SDK. The SDKs
   that can send events are JavaScript and React (`@flagsmith/flagsmith` 12.4.0+), Python (`flagsmith` 6.3.0+), Java
   (`com.flagsmith:flagsmith-java-client` 8.2.0+), Node.js (`@flagsmith/nodejs` 9.1.0+; the older `flagsmith-nodejs`
   package can't), Go (`flagsmith-go-client/v5` v5.3.0+) and Flutter (`flagsmith` 6.2.0+). If the app uses none of
   them, tell me and stop. Find how the app identifies users: exposures and conversions are joined per identity, so
   both must use the same identifier.

3. Connect the Flagsmith CLI. If `flagsmith --version` doesn't report v2 or later, install it with
   `curl -fsSL https://get.flagsmith.com | sh` or `brew install Flagsmith/tap/flagsmith`; use
   `npm install -g @flagsmith/cli` only as a fallback. For Cloud, ask me to run `flagsmith login`; for a local
   instance, run `source <path to flagsmith.env>`. Don't copy that file or its admin API key into this repository,
   and never print the key. Ask me which project and environment to use (`flagsmith project list`,
   `flagsmith environment list --project <project>`) and bind this repository to them with
   `flagsmith init --project <project> --environment <environment key>`. Make the API calls below with
   `flagsmith api <path>` (`--input -` reads a JSON body from stdin). Don't use the Flagsmith MCP server: it can't
   start experiments. The environment must have a warehouse: if
   `GET api/v1/environments/<environment key>/warehouse-connections/` returns none, send me to
   https://docs.flagsmith.com/experimentation/connect-a-warehouse and stop.

4. Create a multivariate flag: `flagsmith feature create <flag> --value control --enabled`, then add each variation
   with `flagsmith feature variant add <flag> --value <value> --key <key> --weight 0`. Every variation needs a key:
   one without a key records no exposures. `control` is reserved for the flag's own value, and `--variants` on
   `feature create` can't set keys. Check with `flagsmith feature get <flag> --json`.

5. Create the metric: `POST api/v1/environments/<environment key>/experiment-metrics/` with
   {"name": "<name>", "aggregation": "occurrence", "direction": "up", "definition": {"version": 1, "event": "<event>"}}
   The event name is case-sensitive and must match what the code sends.

6. Create the experiment: `POST api/v1/environments/<environment key>/experiments/` with
   {"feature": <flag id>, "name": "<name>", "hypothesis": "<hypothesis>",
   "metrics": [{"metric": <metric id>, "expected_direction": "increase"}],
   "experiment_rollout": {"enabled": true, "rollout_percentage": 100,
   "feature_state_value": {"type": "string", "value": "control"},
   "multivariate_feature_state_values": [{"multivariate_feature_option": <variation id>, "percentage_allocation": 50}]}}
   Each variation gets its `percentage_allocation` and control gets the rest. Don't start it yet: starting locks the
   flag and turns on the rollout.

7. Plan the code changes and show them to me. Don't edit anything until I confirm. Then:
   - Install or upgrade the SDK and initialise it with events enabled, using the environment key the app already
     uses for flags. For a local instance, also set the page's two self-hosted options: the API URL
     http://localhost:8000/api/v1/ and, in place of the event ingestion service URL, http://localhost:8000/api/
     (the local instance receives events itself).
   - Identify the user, then get the experiment flag (for example `getExperimentFlag`, or `useExperiment` in React)
     where the user actually sees the variation, and render by its value.
   - Track the conversion event where success happens.
   - Send buffered events before the app exits, as the page shows for this SDK.
   Keep keys out of source control, following how the app already handles configuration. Once the changes are in,
   start the experiment with `POST api/v1/environments/<environment key>/experiments/<id>/start/` and check its
   status is `running`.

8. Offer to send test traffic with a short script that simulates a few hundred users, each with its own identifier:
   get the experiment flag for each one and track the event for some of them. The SDKs send events in batches, so
   send what is left before the script exits: JavaScript `await flushEvents()`, Python
   `EventProcessorConfig(max_buffer_items=1)`, Node.js `await close()`, Java `close()`, Go `FlushEvents(ctx)`,
   Flutter `await flushEvents()`. About a minute later, call
   `POST api/v1/environments/<environment key>/experiments/<id>/results/refresh/` (allowed once every 5 minutes) and
   read `GET .../experiments/<id>/results/`. Finish with a link to the experiment:
   <dashboard>/project/<project id>/environment/<environment key>/experiments/<id>, where the dashboard is
   https://app.flagsmith.com on Cloud or http://localhost:8000 locally.
```

## After it runs

Open the experiment in the dashboard to watch exposures arrive and read the results; see
[Analyse an Experiment](/experimentation/analyse-an-experiment). The flag is locked while the experiment runs.

If the agent stops on an error, the most common causes are:

- **No exposures recorded**: a variation has no key, the user isn't identified before the experiment flag is requested,
  or the process exited before buffered events were sent.
- **Conversions not counted**: the event name doesn't exactly match the metric's event, or the event was sent with a
  different identifier from the exposure.
- **Events not arriving on a local instance**: the SDK is still sending to Flagsmith Cloud. Set the SDK's events URL to
  `http://localhost:8000/api/`.

See [Troubleshooting](/experimentation/run-an-experiment#troubleshooting) for more checks.
