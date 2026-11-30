# v0.1.0 release verification

Checked on 2026-12-01. The final local clean-snapshot run used Python 3.14.7 and Git 2.56.0 on macOS. The [CI workflow](../.github/workflows/ci.yml) tests Python 3.11, 3.12, 3.13 and 3.14 on Ubuntu. Live workflow results are separate from these local checks.

## Published version

[Fixmark v0.1.0](https://github.com/KevinAndrewDong/fixmark/releases/tag/v0.1.0) is public. The annotated tag points to the [initial source commit](https://github.com/KevinAndrewDong/fixmark/commit/3b24f344c6b6c2e16fb5d750fcc32063db015ed9). Both the [main-branch run](https://github.com/KevinAndrewDong/fixmark/actions/runs/46472500705) and the [release-tag run](https://github.com/KevinAndrewDong/fixmark/actions/runs/46472726591) passed all four Python jobs, including wheel installation outside the checkout on Python 3.14.

The public README files and recorded examples were downloaded without authentication and matched the local publication hashes. The release wheel was also downloaded without authentication; its SHA-256 matches the locally built and installed wheel recorded below. The completion record in this document was added after the immutable release tag.

## Engineering checks

| Check | Observed result |
| --- | --- |
| Offline suite in final clean native-filesystem source copy | 59 tests passed in 11.604 seconds |
| Original lifecycle witnesses | 10 known cases × 8 executions; labels consistent within the declared domain |
| Installed wheel outside source checkout | Version, help, import and no-key demo passed |
| Nonempty demo destination | Exit 2; existing fixture preserved |
| Deterministic history | Demo seed and comparison target match the recorded commit IDs |
| Wheel contents | Nine Python modules match source bytes; one dist-info; no AppleDouble sidecars or example/test packages |
| Recorded model evidence | 98 source citations match pinned blobs; all 80 request payloads replay exactly through the final runtime, reproducing 24 completed judgments and both scores |
| Original implementation | Frozen source bundle matches the historical runtime hashes; release hardening is not substituted into original provenance |

The tests use temporary real Git repositories and local HTTP servers. They cover pinned reads despite worktree edits and Git replacement objects, disabled implicit fetch and external diff helpers, streaming Git size bounds, HTTP redirect/size/error handling, configuration parsing, seed-only extraction, unseen or fabricated quotes, helper retrieval, partial coverage, CLI exit status, deterministic fixtures, arm isolation, witness mutations and incomplete paired runs. New regressions cover mutable Git attributes, XDG ignores/attributes, unfinished comparisons and slowly dripping HTTP headers/body. These are engineering checks, not model-accuracy measurements.

Clean wheel: `fixmark-0.1.0-py3-none-any.whl`.

```text
SHA-256 6c6af9a9c02307f4bb543e5f42265e79f2f36873bcbe1c69714859131b48ff37
```

Build commands: `uv build --wheel --out-dir dist`, then install the resulting wheel with `python -m pip install --no-index WHEEL` in a fresh virtual environment. Console checks ran from outside the source checkout. No runtime dependency download was needed. A wheel rebuilt with different timestamps may have a different archive hash; module bytes were checked separately.

## Independent review and fixes

A fresh-context reviewer executed the original isolated source snapshot and installed wheel: 55 tests passed, 80 archived requests replayed exactly, all 98 citations matched, and independent CLI checks rejected traversal and fabricated evidence. A partial-clone Git trace had no fetch child command. That review found no Critical issues, four Important issues and two documentation issues. The Important issues and the final isolated rerun results are:

| Original finding | Fix and observed boundary result |
| --- | --- |
| Mutable `-diff` attributes removed seed code | Pin tracked attributes to the seed and force textual diff; worktree and Git info attributes preserve the seed patch |
| XDG ignore/encoding attributes changed demo history | Disable external excludes/attributes for fixture creation; original seed and `writer.py` remain intact |
| Exhausted turns counted as completed `unknown` judgments | Distinguish review completion; stop with an incomplete record and no score |
| HTTP inactivity timeout allowed endless fragments | Bound caller wait and shut down sockets; HTTP and trusted HTTPS drips stop at a configured 0.16-second deadline (observed 0.167 and 0.163 seconds) |

The same final rerun accepted a trusted local HTTPS completion and rejected a hostname mismatch. Documentation now distinguishes seed metadata from target input, and scan wall time from summed request time. The final patch was verified locally after the one independent review; this does not claim a second independent patch review or new model measurements.

The [recorded model examples](../examples/README.md) report a 12-case declared-label result of 11/12 for the raw fix and 10/12 for the extracted rule. Those judgments, including the label-domain caveat and cross-call ownership mistakes, are separate from passing engineering tests.
