import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixmark.demo import FILES, create_demo
from fixmark.errors import FixmarkError
from tests.support import commit, completion, extracted_rule, git, make_fix, model_server
from tests.test_scan import candidate, judgment

PROJECT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root, self.fix = make_fix(self.base / "repo")

    def call(self, *args, url=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MODEL_", "OPENAI_", "FIXMARK_"))}
        if url:
            env.update({"MODEL_NAME": "stub", "MODEL_BASE_URL": url, "MODEL_API_KEY": "test-only"})
        return subprocess.run([sys.executable, "-m", "fixmark", *map(str, args)],
                              cwd=PROJECT, env=env, capture_output=True, text=True, timeout=30)

    def test_real_http_learn_scan_cli_and_source_unchanged(self):
        def respond(body):
            messages = body["messages"]
            if "Extract ONE" in messages[0]["content"]:
                return completion(extracted_rule())
            if candidate(messages)["path"] == "worker.py" and len(messages) == 2:
                return completion({"action": "read_file", "path": "helpers.py", "start_line": 1, "end_line": 3})
            return completion(judgment(messages, "violation" if candidate(messages)["path"] == "worker.py" else "safe"))
        before = git(self.root, "status", "--porcelain")
        rule, report = self.base / "rule.json", self.base / "report.json"
        with model_server(respond) as (url, _):
            first = self.call("learn", "--repo", self.root, "--commit", self.fix, "--out", rule, url=url)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = self.call("scan", "--repo", self.root, "--rule", rule, "--out", report, url=url)
        self.assertEqual(second.returncode, 1, second.stderr)
        data = json.loads(report.read_text())
        self.assertEqual(data["summary"]["violation"], 1)
        self.assertEqual(data["summary"]["unknown"], 0)
        self.assertEqual(data["metrics"]["model_calls"], 3)
        self.assertEqual(git(self.root, "status", "--porcelain"), before)
        self.assertNotIn("test-only", first.stdout + first.stderr + second.stdout + second.stderr + report.read_text())

    def test_prepare_demo_requires_no_model_and_preserves_existing_directory(self):
        out = self.base / "demo"
        result = self.call("demo", "--out-dir", out, "--prepare-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], "prepared")
        self.assertTrue((out / "repository" / ".git").is_dir())
        second = self.call("demo", "--out-dir", out, "--prepare-only")
        self.assertEqual(second.returncode, 2)
        self.assertTrue((out / "repository" / "writer.py").is_file())

    def test_demo_generator_rejects_nonempty_directory(self):
        with self.assertRaises(FixmarkError):
            create_demo(self.root)

    def test_missing_model_and_bad_rule_are_clean_errors(self):
        result = self.call("learn", "--repo", self.root, "--commit", self.fix, "--out", self.base / "rule.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("MODEL_NAME", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        bad = self.base / "bad.json"
        bad.write_text("not JSON")
        result = self.call("scan", "--repo", self.root, "--rule", bad, "--out", self.base / "report.json")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_unknown_and_no_candidates_exit_three(self):
        rule = self.base / "rule.json"
        with model_server(lambda body: completion(extracted_rule())) as (url, _):
            result = self.call("learn", "--repo", self.root, "--commit", self.fix, "--out", rule, url=url)
        self.assertEqual(result.returncode, 0)
        with model_server(lambda body: completion({"action": "verdict", "verdict": "unknown",
                          "reason": "Need helper contract", "evidence": [], "missing_context": ["helper"]})) as (url, _):
            result = self.call("scan", "--repo", self.root, "--rule", rule, "--out", self.base / "unknown.json", url=url)
            self.assertEqual(result.returncode, 3, result.stderr)
            value = json.loads(rule.read_text())
            value["anchors"] = ["never_seen_symbol("]
            rule.write_text(json.dumps(value))
            result = self.call("scan", "--repo", self.root, "--rule", rule, "--out", self.base / "none.json", url=url)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)["status"], "no_candidates")

    def test_help_and_version(self):
        self.assertEqual(self.call("--help").returncode, 0)
        result = self.call("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("0.1.0", result.stdout)

    def test_progress_escapes_repository_filename_control_characters(self):
        (self.root / "escape\x1b[31m.py").write_text("item = lease_acquire()\n")
        commit(self.root, "source filename containing terminal control")
        rule = self.base / "rule.json"
        with model_server(lambda body: completion(extracted_rule()) if "Extract ONE" in body["messages"][0]["content"]
                          else completion(judgment(body["messages"]))) as (url, _):
            first = self.call("learn", "--repo", self.root, "--commit", self.fix, "--out", rule, url=url)
            self.assertEqual(first.returncode, 0, first.stderr)
            result = self.call("scan", "--repo", self.root, "--rule", rule, "--out", self.base / "report.json", url=url)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Checking", result.stderr)
        self.assertNotIn("\x1b", result.stderr)
        self.assertIn("\\u001b", result.stderr)

    def test_demo_does_not_track_filesystem_metadata(self):
        with mock.patch("fixmark.demo.FILES", {**FILES, "._leases.py": "simulated AppleDouble metadata"}):
            fixture = create_demo(self.base / "clean-demo")
        tracked = git(Path(fixture["repo"]), "ls-files", "-z").split("\0")
        self.assertIn("leases.py", tracked)
        self.assertNotIn("._leases.py", tracked)
