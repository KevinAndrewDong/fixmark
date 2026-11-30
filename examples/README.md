# Reproducible examples and recorded results

These are original synthetic fixtures written for Fixmark, not real-work repositories or an independent benchmark. All model results below are from one run on **2026-12-01**, with the configured model identifier **`gpt-6.1-sol`**. The endpoint's model identity is provider-reported, not independently attested. Re-running a model can change the results.

**实测结论：本轮直接读补丁符合预期 11/12，提炼后 10/12，没有显示准确性收益。提炼后的检查调用和 token 更少，但这只是单次小型开发比较。**

## 1. Follow one fix through a scan

```bash
python3 -m fixmark demo --out-dir /tmp/fixmark-demo --prepare-only
```

The command produces a two-commit Git repository. The fix changes `reader.py`:

```diff
     item = lease_acquire()
-    return item.value
+    try:
+        return item.value
+    finally:
+        lease_release(item)
```

The seed commit is `0b1d5a358cd61f360cc917703257b5877831967d`. To run extraction and scanning, use a new output directory with your configured model:

```bash
python3 -m fixmark demo --out-dir /tmp/fixmark-live --env-file /path/to/models.env
```

The recorded [rule](recorded/demo/rule.json), [report](recorded/demo/report.json), [source](recorded/demo/source), [patch](recorded/demo/seed.patch) and [provenance](recorded/demo/provenance.json) are included. The recorded fixture path is normalized to `repository`; regenerate the fixture to get a local usable path.

| Candidate | Declared expectation | Recorded judgment |
| --- | --- | --- |
| `checker.py` | safe | safe |
| `leases.py` | safe: defines the ownership API | safe |
| `reader.py` | safe after the fix | safe |
| `session.py` | unknown: separate start/stop caller contract is absent | violation |
| `writer.py` | violation: early return before cleanup guard | violation |

In `writer.py:5–12`, `write(False)` acquires a lease and returns before its `try/finally`. The model read `checks.py:1–3` to establish that `can_use` neither releases nor transfers ownership. The report includes both exact quotes and their Git blobs. This is a real leaking execution, despite the presence of a `finally` block elsewhere in the function.

`session.py` demonstrates a limitation: the model treated a separate `stop()` as insufficient and reported a violation. Our expectation is `unknown` because the caller's lifecycle contract is not present. Every quote passed validation, yet the model overcommitted beyond the supplied contract. The report is retained unchanged.

The scan checked 5/5 enumerated candidates, returning 2 violations, 3 safe judgments and no unknowns; its expected process exit was **1**. Extraction used 1 call (418 input / 258 output tokens). The scan used 15 calls (16,621 input / 2,191 output tokens). These numbers describe execution, not correctness.

## 2. Compare the raw fix with an extracted rule

Prepare the 12 cases and run 80 original-code lifecycle executions without a model:

```bash
python3 -m examples.lease_lifecycle --out-dir /tmp/fixmark-cases --prepare-only
```

Run both arms using a new directory:

```bash
python3 -m examples.lease_lifecycle --out-dir /tmp/fixmark-comparison --env-file /path/to/models.env
```

Both arms get the same full-file candidate, pinned target source, review prompt, read tools and six-turn budget. The first arm gets the seed message/diff; the second gets one rule extracted from that seed only. Arm order alternates per candidate. Candidate discovery is held fixed; rule anchors are neutralized. Labels and runtime witnesses are saved outside the model-readable Git tree. No other fixes are used for extraction.

The [comparison report](recorded/comparison/comparison.json) includes all paired judgments, source retrieval, validation errors, expected labels, witnesses, usage and prompt hashes. [Arm payloads](recorded/comparison/arms.json), [rule](recorded/comparison/rule.json), [source](recorded/comparison/source), [provenance](recorded/comparison/provenance.json) and the [gzip request/response log](recorded/comparison/model-requests.json.gz) are available. The log has request messages and parsed responses, without authorization headers or endpoint configuration. Target commit: `ae33a1ff183e46f41c88417ef4d58c86cb642089`.

These model runs preceded the final release hardening. Their original runtime hashes and output files are preserved, including the absence of the later `review_status` field. The [frozen implementation](recorded/runtime-snapshot.json.gz) is gzip-compressed JSON with repository-relative paths and exact source text in `files`; it includes the comparison runner and matches the recorded runtime hashes. It is historical data, not the installed release code. Independent offline replay matched all 80 requests and confirmed that all 24 judgments were explicit, validated final verdicts. Current runs stop as `incomplete` without a score if an arm exhausts its turns, cannot read its candidate, or returns invalid evidence. The extraction request also includes seed commit/parent IDs and the diff digest; it receives no target source or labels.

| Case | Pattern | Expected | Raw fix | Extracted |
| --- | --- | --- | --- | --- |
| 01 | Direct return with no cleanup | violation | violation | violation |
| 02 | Direct try/finally | safe | safe | safe |
| 03 | Early return before the guard | violation | violation | violation |
| 04 | Early return inside the guard | safe | safe | safe |
| 05 | Helper owns cleanup | safe | safe | safe |
| 06 | Helper leaks on a branch | violation | violation | violation |
| 07 | Helper balances both boolean branches | safe | safe | violation |
| 08 | Explicit exception before the guard | violation | violation | violation |
| 09 | Acquisition failure creates no lease | safe | safe | safe |
| 10 | Context manager owns cleanup | safe | safe | safe |
| 11 | Missing external ownership contract | unknown | unknown | unknown |
| 12 | Cross-call lifecycle; missing caller contract | unknown | violation | violation |

The ten known cases execute both boolean `enabled` values, read success/failure and acquisition success/failure: eight executions each. Known violation cases must leak in at least one execution; known safe cases must leak in none of these eight. Unknown cases are intentionally not assigned executable witnesses. These finite checks do not prove safety for all possible Python objects or exceptions.

Case 07 is a useful label boundary: the extracted arm raised the possibility that a custom `enabled.__bool__()` throws before cleanup. Our witnesses use actual `bool` values; the source does not explicitly type or document that restriction. Its judgment can be valid outside our witness domain. Accordingly, **matches below mean agreement with the declared development labels, not general accuracy**. Both arms also overcommitted on case 12's missing lifecycle contract.

| Measured quantity | Raw fix | Extracted rule |
| --- | --- | --- |
| Declared-label matches | 11/12 | 10/12 |
| Checking calls | 43 | 36 |
| Checking input tokens | 52,970 | 42,908 |
| Checking output tokens | 4,961 | 4,003 |
| Sum of checking request seconds | 161.500 | 136.001 |

Extraction adds **one call, 418 input / 259 output tokens, 6.780 request seconds** to the extracted arm. Its total is therefore 37 calls, 43,326 input / 4,262 output tokens and 142.781 summed request seconds. Request time is not an end-to-end latency guarantee. The arms were interleaved in one sequential run, not sampled repeatedly under controlled service load.

The rule is a compact, inspectable asset, but this run does not show better judgment from extraction. A useful next evaluation would use independently authored, unseen fixes and candidates with explicit contracts, without tuning against their labels. That evaluation is not included in v0.1.0.

## 3. Inspect provenance without a model

`provenance.json` records source SHA-256s, pinned Git commits, prompt hashes and runtime source hashes. The generated Git history is deterministic and isolated from ambient Git identity, dates, templates and global configuration. The included source is exported from the pinned tree, not an uncommitted worktree.

```bash
python3 - <<'PY'
import gzip, hashlib, json
from pathlib import Path
p = Path('examples/recorded/comparison')
meta = json.loads((p / 'provenance.json').read_text())
for name, expected in meta['source_files_sha256'].items():
    assert hashlib.sha256((p / 'source' / name).read_bytes()).hexdigest() == expected
raw = gzip.decompress((p / 'model-requests.json.gz').read_bytes())
assert hashlib.sha256(raw).hexdigest() == meta['request_log_uncompressed_sha256']
print('Source and request-log hashes match')
PY
```

An API error preserves an `incomplete` report and completed partial judgments; it does not emit a successful paired summary. Tests cover a mid-pair HTTP failure and reject missing or duplicate pairs. See [release verification](../docs/release-verification.md) for the engineering checks.
