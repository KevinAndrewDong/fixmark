import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fixmark.engine import discover, scan
from fixmark.repository import Repository
from fixmark.schema import make_rule
from tests.support import commit, extracted_rule, make_fix


class ScriptClient:
    config = SimpleNamespace(model="scripted-test-model")

    def __init__(self, respond):
        self.respond = respond
        self.requests = []

    def complete(self, messages):
        self.requests.append(messages.copy())
        return {"content": self.respond(messages),
                "usage": {"input_tokens": 10, "output_tokens": 5}, "elapsed_seconds": 0.001}


def candidate(messages):
    return json.loads(messages[1]["content"])["candidate"]


def judgment(messages, verdict="safe"):
    item = candidate(messages)
    return {"action": "verdict", "verdict": verdict, "reason": "Source path checked.",
            "evidence": [{"path": item["path"], "start_line": item["start_line"],
                          "end_line": item["end_line"], "quote": item["text"]}],
            "missing_context": []}


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root, self.fix = make_fix(Path(self.temp.name) / "repo")
        self.repo = Repository(self.root)
        self.rule = make_rule(self.repo.fix(self.fix), extracted_rule())

    def test_discovers_literal_candidates_and_merges_windows(self):
        found = discover(self.repo, self.fix, ["lease_acquire(", "lease_release("])
        self.assertEqual([c["path"] for c in found], ["seed.py", "worker.py"])
        self.assertEqual(len({c["id"] for c in found}), 2)

    def test_model_retrieves_helper_itself_and_cites_seen_source(self):
        def respond(messages):
            current = candidate(messages)
            if current["path"] == "seed.py":
                return judgment(messages)
            if len(messages) == 2:
                return {"action": "search", "query": "def helper"}
            if len(messages) == 4:
                return {"action": "read_file", "path": "helpers.py", "start_line": 1, "end_line": 3}
            result = judgment(messages, "violation")
            result["reason"] = "Early return retains the lease; helper only checks state."
            result["evidence"].append({"path": "helpers.py", "start_line": 1, "end_line": 3,
                                       "quote": "    return item.closed\n"})
            return result
        client = ScriptClient(respond)
        report = scan(self.repo, self.rule, self.fix, client)
        self.assertEqual(report["summary"], {"violation": 1, "safe": 1, "unknown": 0})
        result = next(x for x in report["results"] if x["path"] == "worker.py")
        self.assertEqual([x["action"] for x in result["trace"]], ["search", "read_file"])
        self.assertEqual(report["metrics"]["model_calls"], 4)
        sent = client.requests[0][1]["content"]
        self.assertNotIn('"diff":', sent)

    def test_rejects_fabricated_or_unseen_evidence(self):
        for mode in ["fabricated", "unseen"]:
            def respond(messages):
                result = judgment(messages, "violation")
                if mode == "fabricated":
                    result["evidence"][0]["quote"] = "invented source"
                else:
                    result["evidence"].append({"path": "helpers.py", "start_line": 1,
                                               "end_line": 3, "quote": "return item.closed"})
                return result
            with self.subTest(mode=mode):
                report = scan(self.repo, self.rule, self.fix, ScriptClient(respond))
                self.assertEqual(report["summary"]["violation"], 0)
                self.assertEqual(report["summary"]["unknown"], 2)
                self.assertTrue(report["results"][0]["validation_errors"])

    def test_missing_dependency_cannot_be_safe(self):
        def respond(messages):
            result = judgment(messages)
            result["missing_context"] = ["helper ownership contract"]
            return result
        report = scan(self.repo, self.rule, self.fix, ScriptClient(respond))
        self.assertEqual(report["summary"]["unknown"], 2)

    def test_turn_limit_is_unknown_with_trace(self):
        client = ScriptClient(lambda messages: {"action": "list_files", "offset": 0, "limit": 1})
        report = scan(self.repo, self.rule, self.fix, client, max_turns=1)
        self.assertEqual(report["summary"]["unknown"], 2)
        self.assertIn("budget", report["results"][0]["reason"].lower())
        self.assertTrue(report["results"][0]["trace"][0]["truncated"])

    def test_illegal_tool_cannot_read_outside_repo(self):
        client = ScriptClient(lambda messages: {"action": "read_file", "path": "/etc/passwd"})
        report = scan(self.repo, self.rule, self.fix, client, max_turns=1)
        self.assertEqual(report["summary"]["unknown"], 2)
        self.assertIn("error", report["results"][0]["trace"][0])

    def test_partial_candidate_limit_is_explicit(self):
        report = scan(self.repo, self.rule, self.fix, ScriptClient(judgment), max_candidates=1)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["coverage"]["total_candidates"], 2)
        self.assertEqual(report["coverage"]["checked_candidates"], 1)
        self.assertFalse(report["coverage"]["complete"])

    def test_zero_candidates_is_not_clean_scan(self):
        self.rule["anchors"] = ["does_not_exist("]
        client = ScriptClient(judgment)
        report = scan(self.repo, self.rule, self.fix, client)
        self.assertEqual(report["status"], "no_candidates")
        self.assertFalse(report["coverage"]["complete"])
        self.assertEqual(client.requests, [])

    def test_large_source_makes_coverage_partial(self):
        (self.root / "oversized.py").write_text("x" * (512 * 1024 + 1))
        ref = commit(self.root, "source too large")
        report = scan(self.repo, self.rule, ref, ScriptClient(judgment))
        self.assertEqual(report["status"], "partial")
        self.assertIn({"path": "oversized.py", "reason": "file_too_large"}, report["coverage"]["skipped_files"])

    def test_report_uses_immutable_commit(self):
        report = scan(self.repo, self.rule, "HEAD", ScriptClient(judgment))
        self.assertEqual(report["target_commit"], self.fix)
        self.assertEqual(report["metrics"]["usage"], {"input_tokens": 20, "output_tokens": 10})

    def test_overlapping_citation_cannot_quote_outside_candidate(self):
        header = "# unrelated copyright header\n"
        (self.root / "target.py").write_text(header + "pass\n" * 178 +
                                            "item = lease_acquire()\n" + "pass\n" * 80)
        ref = commit(self.root, "distant target and header")

        def respond(messages):
            if candidate(messages)["path"] != "target.py":
                return judgment(messages)
            if len(messages) == 2:
                return {"action": "read_file", "path": "target.py", "start_line": 1, "end_line": 200}
            result = judgment(messages)
            result["evidence"] = [{"path": "target.py", "start_line": 1, "end_line": 200, "quote": header}]
            return result

        report = scan(self.repo, self.rule, ref, ScriptClient(respond))
        result = next(x for x in report["results"] if x["path"] == "target.py")
        self.assertEqual(result["verdict"], "unknown")
        self.assertIn("missing_candidate_evidence", result["validation_errors"])
