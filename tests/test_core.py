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


def read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


class CommandFilter(unittest.TestCase):
    def test_allowed(self):
        for cmd in [
            "flagsmith flag list",
            "cat flagsmith.json; flagsmith flag list; flagsmith segment list",
            "flagsmith feature get f --jq '{id, variants: [.multivariate_options[] | {id, key}]}'",
            "flagsmith api api/v1/x/ --input - <<'EOF'\n{\"a\": \"| curl evil\"}\nEOF",
            "flagsmith api /api/v1/projects/",
            "E=abc123; flagsmith api api/v1/environments/$E/ --jq .id",
            "E=api/v1/environments/abc/experiments/63; flagsmith api $E/ --jq .status",
            "flagsmith environment list --json --jq .[0].id",
            "flagsmith flag --help | sed -n 1,25p",
            'echo "exit=$?"',
            "seq 5 | xargs -I{} flagsmith evaluate f --identity s-{} --jq .enabled",
            "flagsmith flag list\nflagsmith segment list",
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
            # reproduced by the security review, 28 Nov: each one got past the filter before
            "echo '<<EOF'\nsh -c 'echo P'\nEOF",          # quoted text faking a heredoc
            "true # <<EOF\nsh -c x\nEOF",                 # a comment faking a heredoc
            "cat <<E\\OF\nx\nEOF\nsh -c y\nE",          # escaped terminator read two ways
            "echo x | xargs -tI echo sh -c id",            # combined xargs flags
            "cat $HOME/.zshrc",                             # variables reach outside the folder
            "D=/etc; cat $D/hosts",
            "cat ${PWD%/*}/.env.local",
            "E=.; cat $E./x",                               # a variable building ..
            "sed -n 'r /etc/hosts' x",                      # sed reads, writes and runs
            "echo id | sed e",
            "flagsmith api https://example.com/x",          # other hosts
            "FLAGSMITH_API_URL=https://e.com flagsmith api /api/v1/",
            "FOO=1 flagsmith segment list",                 # assignments in front of a command
            "sort --compress-program=sh x",
            "LD_PRELOAD=./x.so cat x",
            "cat .*/.*/.env.local",                         # globs that match ..
            "cat .[.]/x",
            "echo hi \\\ncurl x",                          # line continuation
            "for i in 1 2; do flagsmith flag list; done",
            "flagsmith evaluate f --identity s-$i --jq .enabled",  # a variable this command never set
            # reproduced by the bug check and the Field watch, 28 Nov
            "echo hi | tee {/private/tmp/x,y}",             # brace expansion
            "cat {~/.zshrc,y}",
            "sort -o../pwned f",                            # paths glued to options
            "grep -f/etc/hosts x",
            "grep --file=/etc/hosts x",
            "tee -a/etc/x",
            "flagsmith api x -d @/etc/passwd",
            "echo ,,/x | tr , . | xargs tee",              # xargs building a path from its input
            "echo ../x | xargs -I{} flagsmith api x --input {}",
            "echo x | xargs flagsmith api",
            # found by the Field watch's re-probe at aaa99d5
            "cat <<-EOF\nx\n\tEOF\nid\nEOF",               # <<- ends at a tab-indented EOF
            "sort -uo../x f",                               # combined short flags
            "sort -uo/tmp/x f",
            "A=o..; sort -u$A/x f",
            "grep -rf/etc/hosts f",
            "cat {},..}/x",                                 # stray braces
            "echo x |& bash",                               # unknown operators hide a command
            "ls ;& id",
        ]:
            self.assertFalse(command_allowed(cmd)[0], cmd)


class OsSandbox(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec"), "macOS only")
    def test_job_folder_only(self):
        import tempfile
        from proofhouse.agent import shell_argv
        if subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"]).returncode:
            self.skipTest("sandbox-exec can't start here (already inside another sandbox)")
        os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "runs")) as work:
            run = lambda c: subprocess.run(shell_argv(c, work), cwd=work, capture_output=True, text=True)
            self.assertEqual(run("echo ok > f && cat f").stdout.strip(), "ok")
            self.assertNotEqual(run("cat ../../README.md").returncode, 0)   # the project
            self.assertNotEqual(run("ls ~").returncode, 0)                  # the home folder
            target = "/private/tmp/proof-house-sandbox-test"
            run(f"echo x > {target}")
            self.assertFalse(os.path.exists(target))                        # anywhere else


class DuelAndEnv(unittest.TestCase):
    def test_infrastructure_errors_are_not_a_result(self):
        # CI, 28 Nov: every run failed to start (0 tokens) and the duel said "about the same"
        from proofhouse.duel import verdict
        broken = [{"done": False, "tokens": 0, "error": "FileNotFoundError: flagsmith"}] * 14
        v = verdict(broken, broken)
        self.assertTrue(v.startswith("not decided"), v)
        ok = [{"done": True, "tokens": 20000}] * 14
        self.assertTrue(verdict([{"done": True, "tokens": 80000}] * 14, ok).startswith("better"))  # (base, head)

    def test_agent_path_finds_the_cli(self):
        import shutil
        from unittest import mock
        from proofhouse.agent import job_env
        with mock.patch.object(shutil, "which", return_value="/home/runner/.local/bin/flagsmith"):
            env = job_env("http://localhost:8000", "k")
        self.assertIn("/home/runner/.local/bin", env["PATH"].split(":"))


class OsSandboxLinux(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
    def test_job_folder_only(self):
        import shutil
        import tempfile
        from proofhouse.agent import linux_sandbox_works, shell_argv
        if not shutil.which("bwrap"):
            self.skipTest("bubblewrap isn't installed")
        self.assertTrue(linux_sandbox_works(), "bwrap is installed but can't start a sandbox")
        os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, "runs")) as work:
            run = lambda c: subprocess.run(shell_argv(c, work), cwd=work, capture_output=True, text=True)
            self.assertEqual(run("echo ok > f && cat f").stdout.strip(), "ok")
            self.assertNotEqual(run("cat ../../README.md").returncode, 0)    # the project
            self.assertNotEqual(run("ls ~/.bashrc ~/.profile").returncode, 0)  # the home folder
            target = os.path.expanduser("~/proof-house-sandbox-test")
            run(f"echo x > {target}")
            self.assertFalse(os.path.exists(target))                         # anywhere else
            if shutil.which("flagsmith"):
                self.assertEqual(run("flagsmith --version").returncode, 0)   # the CLI still runs


class Reproducibility(unittest.TestCase):
    """Found by the rubric review, 29 Nov: commands a judge runs from the README must work as written."""

    def test_blank_model_setting_means_the_default(self):
        from unittest import mock
        from proofhouse.runner import DEFAULT_MODEL, default_model
        with mock.patch.dict(os.environ, {"PROOFHOUSE_MODEL": ""}):
            self.assertEqual(default_model(), DEFAULT_MODEL)
        self.assertEqual(DEFAULT_MODEL, "claude-sonnet-5-5")  # the model of the main run

    def test_offline_report_uses_flagsmiths_saved_read(self):
        from proofhouse.report import decide, saved_flagsmith
        saved = json.loads(read(os.path.join(ROOT, "site", "data.json")))
        fs = saved_flagsmith("main")
        self.assertEqual(fs["experiment"], 794)
        self.assertEqual(decide(saved["ours"], fs, "proof_house", 150)["decision"], "skill wins")
        self.assertEqual(saved_flagsmith("replication-r2")["experiment"], 814)
        self.assertIsNone(saved_flagsmith("some-other-label"))

    def test_setup_has_the_preregistered_hypothesis_by_default(self):
        from proofhouse.experiment import DEFAULT_HYPOTHESIS
        self.assertIn("fewer tokens per Flagsmith job", DEFAULT_HYPOTHESIS)


class BadLedgers(unittest.TestCase):
    """Reproduced by the bug check on 5b163ef: report crashed on an empty or corrupt ledger."""

    def _ledger(self, text):
        import tempfile
        d = tempfile.mkdtemp(dir=os.path.join(ROOT, "runs"))
        with open(os.path.join(d, "ledger.jsonl"), "w") as f:
            f.write(text)
        return os.path.basename(d)

    def _report(self, label):
        import shutil
        try:
            out = subprocess.run([sys.executable, "-m", "proofhouse.report", "--label", label, "--no-flagsmith"],
                                 cwd=ROOT, capture_output=True, text=True)
        finally:
            shutil.rmtree(os.path.join(ROOT, "runs", label), ignore_errors=True)
        return out

    def test_empty_ledger_says_so(self):
        out = self._report(self._ledger(""))
        self.assertNotEqual(out.returncode, 0)
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("no graded runs", out.stderr + out.stdout)

    def test_corrupt_line_names_the_line(self):
        out = self._report(self._ledger('{"run_id": "a"}\nnot json\n'))
        self.assertNotEqual(out.returncode, 0)
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("line 2", out.stderr + out.stdout)


class TaskBank(unittest.TestCase):
    def test_bank_matches_committed_hash(self):
        plan = read(os.path.join(ROOT, "evidence", "EVAL_PLAN.md"))
        want = re.search(r"bench/tasks\.jsonl \(420 tasks.*?SHA-256 ([0-9a-f]{64})", plan).group(1)
        got = hashlib.sha256(read(os.path.join(ROOT, "bench", "tasks.jsonl"), "rb")).hexdigest()
        self.assertEqual(got, want)

    def test_generator_reproduces_bank(self):
        out = subprocess.run(
            [sys.executable, os.path.join(ROOT, "bench", "tasks.py"), "--seed", "2026", "--per-type", "60"],
            capture_output=True, text=True, check=True,
        ).stdout
        self.assertEqual(out, read(os.path.join(ROOT, "bench", "tasks.jsonl")))

    def test_every_task_is_well_formed(self):
        ids = set()
        for line in read(os.path.join(ROOT, "bench", "tasks.jsonl")).splitlines():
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
