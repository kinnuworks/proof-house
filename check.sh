#!/usr/bin/env bash
# The checks that prove this project works: tests, typecheck, and the end-to-end script
# that walks the demo path in a real browser against the real API, recording a screen
# video of it. Exits non-zero when anything fails.
#
# Keep it fast enough to run often (a few minutes at most), stop any server it starts
# before it exits, and never make a check pass by skipping, weakening or special-casing it.
set -euo pipefail
cd "$(dirname "$0")"

PY=.venv/bin/python
[ -x "$PY" ] || { echo "check.sh: run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }

# 1. Offline: the agent's command filter, the task bank against its committed hash, the report maths.
"$PY" -m unittest tests.test_core

# 2. Against the self-hosted sandbox: every job type's reference solution passes in a fresh
#    organisation, the unsolved state fails, and Production is never touched.
set -a; [ -f .env.local ] && . ./.env.local; set +a
if curl -sf "${SANDBOX_URL:-http://localhost:8000}/health" >/dev/null; then
  PYTHONPATH=. "$PY" bench/reference.py bench/tasks.jsonl 1
  # 3. Our own break test: 11 plausible wrong solutions must not pass the grader.
  PYTHONPATH=. "$PY" bench/break_test.py bench/tasks.jsonl
else
  echo "check.sh: the sandbox Flagsmith at ${SANDBOX_URL:-http://localhost:8000} is not running (docker compose up)"; exit 1
fi

# Evidence labels: once evidence/EVAL_PLAN.md exists, the public text (README, submission text,
# video script) must label every evidence claim for its kind.
if [ -f evidence/EVAL_PLAN.md ] && [ -f evidence_lint.py ]; then
  python3 -I evidence_lint.py
fi

echo "check.sh: all checks passed"
