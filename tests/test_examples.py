import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from examples.lease_lifecycle import (
    comparison_rules, prepare_suite, run_comparison, summarize_pairs, verify_witnesses,
)
from fixmark.demo import create_demo
from fixmark.errors import FixmarkError
from fixmark.model import ChatClient, ModelConfig
from fixmark.repository import Repository
from tests.support import completion, extracted_rule, git, model_server


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def test_demo_history_ignores_ambient_git_identity_dates_and_hash_format(self):
        with mock.patch.dict(os.environ, {
            'GIT_AUTHOR_NAME': 'Outside Author', 'GIT_AUTHOR_EMAIL': 'outside@example.invalid',
            'GIT_COMMITTER_NAME': 'Outside Committer', 'GIT_COMMITTER_EMAIL': 'other@example.invalid',
            'GIT_AUTHOR_DATE': '2001-01-01T01:02:03+0000',
            'GIT_COMMITTER_DATE': '2001-01-01T01:02:03+0000', 'GIT_DEFAULT_HASH': 'sha256',
        }):
            first = create_demo(self.base / 'one')
        with mock.patch.dict(os.environ, {
            'GIT_AUTHOR_DATE': '2020-02-02T02:02:02+0000',
            'GIT_COMMITTER_DATE': '2020-02-02T02:02:02+0000',
        }):
            second = create_demo(self.base / 'two')
        self.assertEqual(first['fix_commit'], second['fix_commit'])
        self.assertEqual(len(first['fix_commit']), 40)
        self.assertEqual(git(Path(first['repo']), 'log', '--format=%ae'),
                         'demo@fixmark.invalid\ndemo@fixmark.invalid')

    def test_suite_witnesses_and_pinned_source_have_separate_labels(self):
        suite = prepare_suite(self.base / 'suite')
        expected = {'violation': 4, 'safe': 6, 'unknown': 2}
        self.assertEqual({label: list(suite['expected'].values()).count(label) for label in expected}, expected)
        self.assertEqual(len(suite['candidates']), 12)
        repo = Repository(suite['repo'])
        tree_files = git(Path(suite['repo']), 'ls-tree', '-r', '--name-only', suite['target_commit']).splitlines()
        self.assertNotIn('fixture.json', tree_files)
        self.assertNotIn('expected.json', tree_files)
        for path in tree_files:
            if path.endswith('.py'):
                source = repo.read(suite['target_commit'], path, 1, 200)['text']
                self.assertNotIn('expected_verdict', source)
                self.assertNotIn('leaking_executions', source)
        self.assertEqual(len(suite['witnesses']), 10)
        for witness in suite['witnesses']:
            self.assertEqual(witness['scenarios'], 8)
            if suite['expected'][witness['path']] == 'safe':
                self.assertEqual(witness['leaking_executions'], 0)
            else:
                self.assertGreater(witness['leaking_executions'], 0)

    def test_demo_history_ignores_xdg_ignore_and_attributes(self):
        baseline = create_demo(self.base / 'baseline')
        config = self.base / 'xdg' / 'git'
        config.mkdir(parents=True)
        for name, content in (('ignore', 'writer.py\n'),
                              ('attributes', '*.py working-tree-encoding=UTF-16\n')):
            with self.subTest(name=name):
                (config / name).write_text(content)
                with mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': str(config.parent)}):
                    fixture = create_demo(self.base / name)
                self.assertEqual(fixture['fix_commit'], baseline['fix_commit'])
                self.assertIn('writer.py', Repository(fixture['repo']).files(fixture['fix_commit']))
                (config / name).unlink()

    def test_witness_rejects_new_leak_and_missing_expected_leak(self):
        suite = prepare_suite(self.base / 'suite')
        repo = Path(suite['repo'])
        safe = (repo / 'sample_02.py').read_text()
        leaking = (repo / 'sample_01.py').read_text()
        (repo / 'sample_02.py').write_text(leaking)
        with self.assertRaisesRegex(FixmarkError, 'sample_02'):
            verify_witnesses(repo)
        (repo / 'sample_02.py').write_text(safe)
        (repo / 'sample_01.py').write_text(safe)
        with self.assertRaisesRegex(FixmarkError, 'sample_01'):
            verify_witnesses(repo)

    def test_comparison_keeps_raw_seed_and_extraction_in_separate_payloads(self):
        seed = {'message': 'RAW_SEED_MESSAGE', 'diff': 'RAW_SEED_DIFF'}
        extracted = {**extracted_rule(), 'rule': 'EXTRACTED_RULE_ONLY',
                     'source': seed, 'generation': {'model': 'PRIVATE_METADATA'}}
        arms = comparison_rules(seed, extracted)
        raw = json.dumps(arms['raw_seed'])
        learned = json.dumps(arms['extracted_rule'])
        self.assertIn('RAW_SEED_DIFF', raw)
        self.assertNotIn('EXTRACTED_RULE_ONLY', raw)
        self.assertIn('EXTRACTED_RULE_ONLY', learned)
        self.assertNotIn('RAW_SEED_', learned)
        self.assertNotIn('PRIVATE_METADATA', learned)
        self.assertEqual(arms['raw_seed']['anchors'], [])
        self.assertEqual(arms['extracted_rule']['anchors'], [])

    def test_incomplete_or_duplicate_pair_cannot_produce_a_summary(self):
        expected = {'sample.py': 'safe'}
        with self.assertRaises(FixmarkError):
            summarize_pairs([{'path': 'sample.py', 'raw_seed': {'verdict': 'safe'}}], expected)
        pair = {'path': 'sample.py', 'raw_seed': {'verdict': 'safe', 'review_status': 'complete'},
                'extracted_rule': {'verdict': 'unknown', 'review_status': 'complete'}}
        with self.assertRaises(FixmarkError):
            summarize_pairs([pair, pair], expected)
        result = summarize_pairs([pair], expected)
        self.assertEqual(result['raw_seed']['matches'], 1)
        self.assertEqual(result['extracted_rule']['matches'], 0)
        self.assertEqual(result['extracted_rule']['confusion']['safe']['unknown'], 1)
        for status in ('budget_exhausted', 'source_unavailable', 'invalid_verdict', None):
            with self.subTest(status=status), self.assertRaises(FixmarkError):
                pair['extracted_rule']['review_status'] = status
                summarize_pairs([pair], expected)

    @staticmethod
    def respond(body, usage=False):
        if 'Extract ONE' in body['messages'][0]['content']:
            rule = extracted_rule()
            rule['evidence'] = [{'source': 'message', 'quote': 'Balance reader\'s successful lease_acquire'}]
            return completion(rule, usage=usage)
        return completion({'action': 'verdict', 'verdict': 'unknown', 'reason': 'Need more evidence.',
                           'evidence': [], 'missing_context': ['Lifecycle evidence.']}, usage=usage)

    def test_http_comparison_records_counterbalanced_complete_pairs_and_missing_usage(self):
        with model_server(self.respond) as (url, requests):
            report = run_comparison(self.base / 'comparison', ChatClient(ModelConfig(url, 'test-model')))
        self.assertEqual(report['status'], 'complete')
        self.assertEqual(len(report['pairs']), 12)
        self.assertEqual(report['pairs'][0]['order'], ['raw_seed', 'extracted_rule'])
        self.assertEqual(report['pairs'][1]['order'], ['extracted_rule', 'raw_seed'])
        self.assertEqual(report['metrics']['raw_seed']['model_calls'], 12)
        self.assertIsNone(report['metrics']['raw_seed']['usage']['input_tokens'])
        self.assertIsNone(report['metrics']['extracted_rule']['usage']['output_tokens'])
        self.assertEqual(len(requests), 25)
        self.assertNotIn('leaking_executions', json.dumps([r['body'] for r in requests]))
        self.assertNotIn('expected_verdict', json.dumps([r['body'] for r in requests]))

    def test_http_failure_leaves_incomplete_record_and_raises(self):
        calls = 0
        def respond(body):
            nonlocal calls
            calls += 1
            return (500, {'error': 'unavailable'}) if calls == 3 else self.respond(body)
        with model_server(respond) as (url, _):
            with self.assertRaises(FixmarkError):
                run_comparison(self.base / 'failed', ChatClient(ModelConfig(url, 'test-model')))
        report = json.loads((self.base / 'failed' / 'comparison.json').read_text())
        self.assertEqual(report['status'], 'incomplete')
        self.assertNotIn('summary', report)
        self.assertEqual(len(report['pairs']), 1)
        self.assertIn('raw_seed', report['pairs'][0])
        self.assertNotIn('extracted_rule', report['pairs'][0])

    def test_turn_exhaustion_is_incomplete_and_cannot_score_as_unknown(self):
        def respond(body):
            if 'Extract ONE' in body['messages'][0]['content']:
                return self.respond(body)
            return completion({'action': 'list_files', 'limit': 1})
        with model_server(respond) as (url, _):
            with self.assertRaisesRegex(FixmarkError, 'completed'):
                run_comparison(self.base / 'exhausted', ChatClient(ModelConfig(url, 'test-model')))
        report = json.loads((self.base / 'exhausted' / 'comparison.json').read_text())
        self.assertEqual(report['status'], 'incomplete')
        self.assertNotIn('summary', report)
