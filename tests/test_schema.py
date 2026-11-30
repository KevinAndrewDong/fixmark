import copy
import tempfile
import unittest
from pathlib import Path

from fixmark.errors import FixmarkError
from fixmark.repository import Repository
from fixmark.schema import make_rule, read_rule, validate_rule, write_json
from tests.support import extracted_rule, make_fix


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root, fix = make_fix(Path(self.temp.name) / "repo")
        self.seed = Repository(root).fix(fix)

    def test_rule_preserves_seed_and_validates(self):
        rule = make_rule(self.seed, extracted_rule())
        self.assertEqual(validate_rule(rule), rule)
        self.assertEqual(rule["source"]["commit"], self.seed["commit"])
        self.assertEqual(len(rule["source"]["diff_sha256"]), 64)

    def test_rejects_invented_seed_citation(self):
        result = extracted_rule()
        result["evidence"][0]["quote"] = "code that never appeared"
        with self.assertRaises(FixmarkError):
            make_rule(self.seed, result)

    def test_rejects_modified_diff_and_empty_anchors(self):
        original = make_rule(self.seed, extracted_rule())
        altered = copy.deepcopy(original)
        altered["source"]["diff"] += "tampered"
        with self.assertRaises(FixmarkError):
            validate_rule(altered)
        original["anchors"] = []
        with self.assertRaises(FixmarkError):
            validate_rule(original)

    def test_rejects_wrong_types(self):
        for key, value in [("rule", 4), ("anchors", "lease_acquire"), ("evidence", [])]:
            result = extracted_rule()
            result[key] = value
            with self.subTest(key=key), self.assertRaises(FixmarkError):
                make_rule(self.seed, result)

    def test_atomic_json_output(self):
        import json
        path = Path(self.temp.name) / "output" / "rule.json"
        rule = make_rule(self.seed, extracted_rule())
        write_json(path, rule)
        self.assertEqual(json.loads(path.read_text()), rule)
        self.assertEqual([x.name for x in path.parent.iterdir()], ["rule.json"])

    def test_malformed_nested_citation_source_is_a_clean_error(self):
        for source in ([], {}, None, True):
            value = extracted_rule()
            value["evidence"][0]["source"] = source
            with self.subTest(source=source), self.assertRaises(FixmarkError):
                make_rule(self.seed, value)

    def test_deeply_nested_rule_json_is_a_clean_error(self):
        path = Path(self.temp.name) / "nested.json"
        path.write_text("[" * 2000 + "0" + "]" * 2000)
        with self.assertRaises(FixmarkError):
            read_rule(path)
