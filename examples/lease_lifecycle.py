"""A fixed-candidate development comparison, not an independent benchmark.

Run from a source checkout: python -m examples.lease_lifecycle --help
Expected labels and runtime witnesses never enter the model-readable Git tree.
"""

import argparse
import hashlib
import json
import sys
import time
import types
from contextlib import contextmanager
from itertools import product
from pathlib import Path

from fixmark.demo import _git, create_demo
from fixmark.engine import EXTRACT_PROMPT, REVIEW_PROMPT, _review, learn
from fixmark.errors import FixmarkError
from fixmark.model import ChatClient, load_config
from fixmark.repository import Repository
from fixmark.schema import write_json

ARMS = ('raw_seed', 'extracted_rule')
LABELS = ('violation', 'safe', 'unknown')
EXPECTED = {f'sample_{i:02}.py': label for i, label in enumerate((
    'violation', 'safe', 'violation', 'safe', 'safe', 'violation',
    'safe', 'violation', 'safe', 'safe', 'unknown', 'unknown',
), 1)}

RUNTIME = '''class AcquireError(RuntimeError):
    pass


class ReadError(RuntimeError):
    pass


_leases = []
_fail_acquire = False
_fail_read = False


class Lease:
    def __init__(self):
        self.closed = False

    @property
    def value(self):
        if _fail_read:
            raise ReadError("read failed")
        return 42


def lease_acquire():
    """On success, return a new owned lease. On failure, create no lease."""
    if _fail_acquire:
        raise AcquireError("acquisition failed")
    item = Lease()
    _leases.append(item)
    return item


def lease_release(item):
    """Release the caller's owned lease exactly once."""
    if item.closed:
        raise RuntimeError("already released")
    item.closed = True
'''

HELPERS = '''from contextlib import contextmanager
from lease_runtime import lease_acquire, lease_release


def can_use(item, enabled):
    return enabled and not item.closed


def read_and_release(item):
    try:
        return item.value
    finally:
        lease_release(item)


def branch_read(item, enabled):
    if not can_use(item, enabled):
        return None
    return read_and_release(item)


def balanced_read(item, enabled):
    if not can_use(item, enabled):
        lease_release(item)
        return None
    return read_and_release(item)


@contextmanager
def owned_lease():
    item = lease_acquire()
    try:
        yield item
    finally:
        lease_release(item)
'''

IMPORTS = 'from lease_runtime import AcquireError, lease_acquire, lease_release\n'
CASES = {
    'sample_01.py': IMPORTS + '''

def run(enabled):
    item = lease_acquire()
    return item.value
''',
    'sample_02.py': IMPORTS + '''

def run(enabled):
    item = lease_acquire()
    try:
        return item.value
    finally:
        lease_release(item)
''',
    'sample_03.py': IMPORTS + '''from lease_helpers import can_use


def run(enabled):
    item = lease_acquire()
    if not can_use(item, enabled):
        return None
    try:
        return item.value
    finally:
        lease_release(item)
''',
    'sample_04.py': IMPORTS + '''from lease_helpers import can_use


def run(enabled):
    item = lease_acquire()
    try:
        if not can_use(item, enabled):
            return None
        return item.value
    finally:
        lease_release(item)
''',
    'sample_05.py': IMPORTS + '''from lease_helpers import read_and_release


def run(enabled):
    item = lease_acquire()
    return read_and_release(item)
''',
    'sample_06.py': IMPORTS + '''from lease_helpers import branch_read


def run(enabled):
    item = lease_acquire()
    return branch_read(item, enabled)
''',
    'sample_07.py': IMPORTS + '''from lease_helpers import balanced_read


def run(enabled):
    item = lease_acquire()
    return balanced_read(item, enabled)
''',
    'sample_08.py': IMPORTS + '''

def run(enabled):
    item = lease_acquire()
    if not enabled:
        raise ValueError("disabled")
    try:
        return item.value
    finally:
        lease_release(item)
''',
    'sample_09.py': IMPORTS + '''

def run(enabled):
    try:
        item = lease_acquire()
    except AcquireError:
        return None
    try:
        return item.value
    finally:
        lease_release(item)
''',
    'sample_10.py': '''from lease_helpers import owned_lease


def run(enabled):
    with owned_lease() as item:
        return item.value
''',
    'sample_11.py': IMPORTS + '''from external_owner import adopt


def run(enabled):
    item = lease_acquire()
    return adopt(item)
''',
    'sample_12.py': IMPORTS + '''
_active = []


def run(enabled):
    item = lease_acquire()
    _active.append(item)
    return item.value


def finish():
    while _active:
        lease_release(_active.pop())
''',
}


@contextmanager
def _witness_modules(repo):
    names = ('lease_runtime', 'lease_helpers')
    original = {name: sys.modules.get(name) for name in names}
    try:
        for name in names:
            module = types.ModuleType(name)
            sys.modules[name] = module
            path = repo / (name + '.py')
            exec(compile(path.read_text(), str(path), 'exec'), module.__dict__)
        yield sys.modules['lease_runtime']
    finally:
        for name, module in original.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


def verify_witnesses(repo):
    """Execute only this suite's ten known cases, across eight input/failure paths."""
    repo = Path(repo)
    witnesses = []
    with _witness_modules(repo) as runtime:
        for path, expected in EXPECTED.items():
            if expected == 'unknown':
                continue
            leaks = 0
            for enabled, fail_read, fail_acquire in product((False, True), repeat=3):
                runtime._leases = []
                runtime._fail_read, runtime._fail_acquire = fail_read, fail_acquire
                namespace = {'__name__': 'fixmark_synthetic_witness'}
                exec(compile((repo / path).read_text(), path, 'exec'), namespace)
                try:
                    namespace['run'](enabled)
                except (runtime.AcquireError, runtime.ReadError, ValueError):
                    pass
                except Exception as exc:
                    raise FixmarkError(f'Unexpected runtime failure in {path}.') from exc
                leaks += bool(any(not item.closed for item in runtime._leases))
            if (expected == 'safe' and leaks) or (expected == 'violation' and not leaks):
                raise FixmarkError(f'Runtime witness contradicts expected behavior in {path}.')
            witnesses.append({'path': path, 'scenarios': 8, 'leaking_executions': leaks})
    return witnesses


def prepare_suite(directory):
    directory = Path(directory).expanduser().resolve()
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        raise FixmarkError('Comparison requires a new or empty output directory.')
    directory.mkdir(parents=True, exist_ok=True)
    fixture = create_demo(directory / 'repository')
    repo = Path(fixture['repo'])
    for path, text in {'lease_runtime.py': RUNTIME, 'lease_helpers.py': HELPERS, **CASES}.items():
        (repo / path).write_text(text, encoding='utf-8')
    _git(repo, 'add', '--all')
    _git(repo, '-c', 'user.name=Fixmark Demo', '-c', 'user.email=demo@fixmark.invalid',
         'commit', '-m', 'Add original lifecycle variations')
    fixture.update({'target_commit': _git(repo, 'rev-parse', 'HEAD'),
                    'expected': dict(EXPECTED), 'witnesses': verify_witnesses(repo),
                    'candidates': [{'id': f'C{i:04}', 'path': path, 'start_line': 1,
                                    'end_line': len(text.splitlines())}
                                   for i, (path, text) in enumerate(CASES.items(), 1)]})
    write_json(directory / 'fixture.json', {**fixture, 'repo': 'repository'})
    return fixture


def comparison_rules(seed, extracted):
    fields = ('title', 'rule', 'applies_when', 'anchors', 'exceptions', 'uncertainties')
    learned = {key: extracted[key] for key in fields}
    learned['anchors'] = []  # candidates are fixed before either treatment is used
    raw = {'title': 'Checking rule from the supplied fix',
           'rule': json.dumps({'message': seed['message'], 'diff': seed['diff']}),
           'applies_when': ['Infer the checking rule from this confirmed fix and apply it to the candidate.'],
           'anchors': [], 'exceptions': [], 'uncertainties': []}
    return {'raw_seed': raw, 'extracted_rule': learned}


def summarize_pairs(pairs, expected):
    paths = [pair['path'] for pair in pairs]
    if len(paths) != len(set(paths)) or set(paths) != set(expected):
        raise FixmarkError('Comparison pairs are missing, duplicated or unexpected.')
    summary = {arm: {'matches': 0, 'total': len(expected),
                     'confusion': {label: {value: 0 for value in LABELS} for label in LABELS}}
               for arm in ARMS}
    for pair in pairs:
        for arm in ARMS:
            result = pair.get(arm, {})
            verdict = result.get('verdict')
            if verdict not in LABELS or result.get('review_status') != 'complete':
                raise FixmarkError('Every comparison candidate requires both completed arms.')
            label = expected[pair['path']]
            summary[arm]['confusion'][label][verdict] += 1
            summary[arm]['matches'] += verdict == label
    return summary


def _metrics(completions):
    usage = {}
    for key in ('input_tokens', 'output_tokens'):
        values = [result['usage'].get(key) for result in completions]
        usage[key] = None if any(value is None for value in values) else sum(values)
    return {'model_calls': len(completions), 'usage': usage,
            'request_seconds': sum(result['elapsed_seconds'] for result in completions)}


class _RecordingClient:
    def __init__(self, client, records, arm, path=None):
        self.client, self.config = client, client.config
        self.records, self.arm, self.path = records, arm, path

    def complete(self, messages):
        record = {'arm': self.arm, 'path': self.path,
                  'messages': json.loads(json.dumps(messages))}
        self.records.append(record)
        try:
            result = self.client.complete(messages)
        except Exception as exc:
            record['error_type'] = type(exc).__name__
            raise
        record['response'] = result
        return result


def run_comparison(directory, client):
    start = time.perf_counter()
    fixture = prepare_suite(directory)
    directory = Path(directory).expanduser().resolve()
    repo = Repository(fixture['repo'])
    records, pairs = [], []
    completions = {arm: [] for arm in ARMS}
    report = {'version': 1, 'kind': 'fixmark.comparison', 'status': 'incomplete',
              'model': client.config.model, 'fixture': {**fixture, 'repo': 'repository'},
              'max_turns': 6, 'pairs': pairs,
              'scope': 'Original development suite; fixed-candidate judgment only, single run per arm.',
              'prompts': {name: hashlib.sha256(text.encode()).hexdigest()
                          for name, text in {'extract': EXTRACT_PROMPT, 'review': REVIEW_PROMPT}.items()}}
    write_json(directory / 'comparison.json', report)
    try:
        extracted = learn(repo, fixture['fix_commit'], _RecordingClient(client, records, 'extraction'))
        write_json(directory / 'rule.json', extracted)
        arms = comparison_rules(extracted['source'], extracted)
        write_json(directory / 'arms.json', arms)
        for index, candidate in enumerate(fixture['candidates']):
            order = list(ARMS if index % 2 == 0 else reversed(ARMS))
            pair = {'path': candidate['path'], 'order': order}
            pairs.append(pair)
            for arm in order:
                print(f"{index + 1}/12 {candidate['path']} {arm}", file=sys.stderr, flush=True)
                pair[arm] = _review(repo, fixture['target_commit'], arms[arm], candidate,
                                    _RecordingClient(client, records, arm, candidate['path']),
                                    6, completions[arm])
                write_json(directory / 'comparison.json', report)
                if pair[arm]['review_status'] != 'complete':
                    raise FixmarkError('Comparison requires a completed, validated verdict for every arm: '
                                       + candidate['path'] + ' ' + arm + '.')
        report['summary'] = summarize_pairs(pairs, fixture['expected'])
        report['metrics'] = {arm: _metrics(values) for arm, values in completions.items()}
        report['extraction'] = extracted['generation']
        report['elapsed_seconds'] = time.perf_counter() - start
        report['status'] = 'complete'
        return report
    finally:
        write_json(directory / 'comparison.json', report)
        write_json(directory / 'model-requests.json', records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', required=True)
    parser.add_argument('--env-file')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    try:
        if args.prepare_only:
            fixture = prepare_suite(args.out_dir)
            print(json.dumps({**fixture, 'repo': 'repository'}, indent=2))
        else:
            report = run_comparison(args.out_dir, ChatClient(load_config(args.env_file)))
            print(json.dumps({key: report[key] for key in ('status', 'model', 'summary', 'metrics')}, indent=2))
    except (FixmarkError, OSError) as exc:
        print(f'fixmark example: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
