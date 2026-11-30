import json
import tempfile
import unittest
from pathlib import Path

from fixmark.engine import learn
from fixmark.errors import FixmarkError
from fixmark.model import ChatClient, ModelConfig
from fixmark.repository import Repository
from tests.support import completion, extracted_rule, make_fix, model_server


class LearnTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root, self.fix = make_fix(Path(self.temp.name) / "repo")
        self.repo = Repository(root)

    def test_only_seed_is_provided_to_extraction(self):
        with model_server(lambda body: completion(extracted_rule())) as (url, requests):
            rule = learn(self.repo, self.fix, ChatClient(ModelConfig(url, "test", "")))
        sent = json.dumps(requests[0]["body"])
        self.assertNotIn("def worker", sent)
        self.assertNotIn("def helper", sent)
        self.assertEqual(rule["source"]["commit"], self.fix)
        self.assertEqual(rule["generation"]["model_calls"], 1)

    def test_hallucinated_extraction_never_becomes_rule(self):
        result = extracted_rule()
        result["evidence"][0]["quote"] = "invented fix"
        with model_server(lambda body: completion(result)) as (url, _):
            with self.assertRaises(FixmarkError):
                learn(self.repo, self.fix, ChatClient(ModelConfig(url, "test", "")))
