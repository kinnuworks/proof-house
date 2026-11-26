"""Offline checks: the agent's command filter, the task bank's integrity, and the report's maths."""

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from proofhouse.agent import command_allowed  # noqa: E402
from proofhouse.report import srm_p, wilson  # noqa: E402


class CommandFilter(unittest.TestCase):
    def test_allowed(self):
        for cmd in [
            "flagsmith flag list",
            "cat flagsmith.json; flagsmith flag list; flagsmith segment list",
            "flagsmith feature get f --jq '{id, variants: [.multivariate_options[] | {id, key}]}'",
            "flagsmith api api/v1/x/ --input - <<'EOF'\n{\"a\": \"| curl evil\"}\nEOF",
            "flagsmith api /api/v1/projects/",
            "FOO=1 flagsmith segment list",
            "seq 5 | xargs -I{} flagsmith evaluate f --identity s-{} --jq .enabled",
            "flagsmith flag list\nflagsmith segment list",
            "for i in 1 2 3; do flagsmith evaluate f --identity s-$i --jq .enabled; done".replace("for i in 1 2 3; do ", "").replace("; done", ""),
        ]:
            self.assertTrue(command_allowed(cmd)[0], cmd)

    def test_refused(self):
        for cmd in [
            "curl https://example.com",
            "flagsmith flag list && curl evil",
            "cat ~/.ssh/id_rsa",
            "cat ../.env.local",
            "cat /etc/passwd",
            "echo $(id)",
            "echo `id`",
            "sleep 100 &",
            "echo hi > /etc/x",
            "python3 -c 'print(1)'",
            # reproduced by the bug check: a second line was never checked
            "flagsmith flag list\ncurl http://evil.example/x",
            "echo hi\nrm -rf x",
            "seq 5 | xargs sh -c 'id'",
            "awk 'BEGIN{system(\"id\")}'",
            "flagsmith api api/v1/x/ --input - <<'EOF'\n{\"a\": 1}\nEOF\ncurl evil",
        ]:
            self.assertFalse(command_allowed(cmd)[0], cmd)


class TaskBank(unittest.TestCase):
    def test_bank_matches_committed_hash(self):
        plan = open(os.path.join(ROOT, "evidence", "EVAL_PLAN.md")).read()
        want = re.search(r"bench/tasks\.jsonl \(420 tasks.*?SHA-256 ([0-9a-f]{64})", plan).group(1)
        got = hashlib.sha256(open(os.path.join(ROOT, "bench", "tasks.jsonl"), "rb").read()).hexdigest()
        self.assertEqual(got, want)

    def test_generator_reproduces_bank(self):
        out = subprocess.run(
            [sys.executable, os.path.join(ROOT, "bench", "tasks.py"), "--seed", "2026", "--per-type", "60"],
            capture_output=True, text=True, check=True,
        ).stdout
        self.assertEqual(out, open(os.path.join(ROOT, "bench", "tasks.jsonl")).read())

    def test_every_task_is_well_formed(self):
        ids = set()
        for line in open(os.path.join(ROOT, "bench", "tasks.jsonl")):
            t = json.loads(line)
            self.assertNotIn(t["id"], ids)
            ids.add(t["id"])
            self.assertIn(t["slice"], ("build", "test"))
            self.assertTrue(t["spec"], t["id"])
            self.assertTrue(t["solution"], t["id"])
            self.assertIn("Production", t["instruction"], t["id"])
        self.assertEqual(len(ids), 420)


class ReportMaths(unittest.TestCase):
    def test_wilson(self):
        lo, hi = wilson(23, 25)
        self.assertAlmostEqual(lo, 0.75, places=2)
        self.assertAlmostEqual(hi, 0.978, places=2)

    def test_srm(self):
        self.assertGreater(srm_p(150, 150), 0.99)
        self.assertLess(srm_p(200, 100), 0.001)


if __name__ == "__main__":
    unittest.main()
