---
name: flagsmith-jobs
description: Do whole Flagsmith jobs with the Flagsmith CLI v2 in few commands - segment targeting, per-segment values, percentage rollouts, kill switches, releases, and setting up and starting an A/B experiment - then prove the result with flagsmith evaluate. Use whenever a task changes Flagsmith flags, segments, overrides or experiments.
license: MIT
---
# Flagsmith jobs with the CLI

The folder is bound to one project and its Development environment (`flagsmith.json`). Every command below acts on Development unless you pass another environment. Never touch Production unless the task names it.

Work in this order, and don't read `--help`: the commands are all here.
1. Look once, in one command: `cat flagsmith.json; flagsmith flag list; flagsmith segment list`. `flagsmith.json` holds the project id and the Development environment's key (`environment`), called `<EK>` below.
2. Make the change with the recipe below.
3. Prove it with `flagsmith evaluate` for one identity that should match and one that shouldn't, then stop and say what you did in one line.

## Recipes

Segment rules are JSON: `{"type":"ALL","rules":[{"type":"ANY","conditions":[...]}]}`. Each `ANY` group is an OR of its conditions; the groups inside `ALL` are ANDed. A condition is `{"operator":"EQUAL","property":"<trait>","value":"<value>"}`.

**Turn a flag on for a segment** (flag stays off for everyone else):
```
flagsmith segment create <seg> --rules '{"type":"ALL","rules":[{"type":"ANY","conditions":[{"operator":"EQUAL","property":"country","value":"IN"}]}]}'
flagsmith flag update <flag> --segment <seg> --enable --yes
```

**A different value for a segment** (flag stays on for all):
```
flagsmith segment create <seg> --rules '<rules>'
flagsmith flag update <flag> --segment <seg> --enable --value <value> --yes
```

**AND of two traits, OR inside one** (country is IN or US, and plan is pro): two `ANY` groups:
```
--rules '{"type":"ALL","rules":[{"type":"ANY","conditions":[{"operator":"EQUAL","property":"country","value":"IN"},{"operator":"EQUAL","property":"country","value":"US"}]},{"type":"ANY","conditions":[{"operator":"EQUAL","property":"plan","value":"pro"}]}]}'
```

**Percentage rollout** (on for N% of identities): the condition has `"property": null`. A blank `""` property is rejected.
```
flagsmith segment create <seg> --rules '{"type":"ALL","rules":[{"type":"ANY","conditions":[{"operator":"PERCENTAGE_SPLIT","property":null,"value":"25"}]}]}'
flagsmith flag update <flag> --segment <seg> --enable --yes
```

**Kill switch** (off for everyone in Development, overrides included): turn off the default and every segment override that turns it on.
```
flagsmith flag update <flag> --disable --yes
flagsmith flag update <flag> --segment <seg> --disable --yes
```

**Release to everyone and remove a segment override**: enable the default, then delete the override through the API (the CLI has no delete for it). Three ids are needed: the feature id, the environment id, then the override's id.
```
flagsmith flag update <flag> --enable --yes
flagsmith feature get <flag> --jq .id; flagsmith api api/v1/environments/<EK>/ --jq .id
flagsmith api "api/v1/features/feature-segments/?feature=<FID>&environment=<ENV_ID>" --jq '.results[] | {id, segment}'
flagsmith api api/v1/features/feature-segments/<OVERRIDE_ID>/ -X DELETE
```

**Set up and start an A/B experiment** (the CLI has no experiment commands; use `flagsmith api` with `<EK>` from `flagsmith.json`):
```
flagsmith feature create <flag> --value <control> --enabled
flagsmith feature variant add <flag> --value <variation> --key <key> --weight 0
flagsmith feature get <flag> --jq '{id, variants: [.multivariate_options[] | {id, key}]}'
flagsmith api api/v1/environments/<EK>/experiment-metrics/ --input - <<'EOF'
{"name":"<event>","aggregation":"occurrence","direction":"up","definition":{"version":1,"event":"<event>"}}
EOF
flagsmith api api/v1/environments/<EK>/experiments/ --input - <<'EOF'
{"feature":<FID>,"name":"<flag> test","hypothesis":"<one sentence>","metrics":[{"metric":<MID>,"expected_direction":"increase"}],
 "experiment_rollout":{"enabled":true,"rollout_percentage":100,"feature_state_value":{"type":"string","value":"<control>"},
 "multivariate_feature_state_values":[{"multivariate_feature_option":<VARIANT_ID>,"percentage_allocation":50}]}}
EOF
flagsmith api api/v1/environments/<EK>/experiments/<XID>/start/ -X POST
```
Every variation needs a key (a variation without one records no exposures). Control gets whatever the variations don't. Check with `flagsmith api api/v1/environments/<EK>/experiments/<XID>/ --jq .status` (want `running`).

## Proving it
```
flagsmith evaluate <flag> --identity check-1 --trait country=IN --jq '{enabled, value}'
flagsmith evaluate <flag> --identity check-2 --trait country=US --jq '{enabled, value}'
```
For a percentage rollout, sample a few identities rather than hundreds: `for i in 1 2 3 4 5 6 7 8; do flagsmith evaluate <flag> --identity s-$i --jq .enabled; done`.

## Keep output small
Use `--jq` to fetch only the field you need. Don't print whole JSON documents, don't loop over hundreds of identities, and don't re-run a command whose output you already have.
