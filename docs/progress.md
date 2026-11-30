# MVP ledger — plan: docs/plan.md

2026-11-30: task started. Prior research reviewed; no existing application repository. Implementation will use a new isolated directory and branch, not user work repositories.

Design choice: Python standard-library CLI with an explicit compatible model endpoint. This is the implementer's choice under the user's MVP request.

Builder check: accepted external-helper isolation, byte/result limits and no-candidate exit 3. Seed decision: reject both root and merge commits because v1 requires an unambiguous before/fix pair. First task tests observed RED: two missing-package import failures before implementation.

Task 1 test correction: fixture has 5 lines, not 6; corrected its end-line expectation after inspecting the literal fixture. Added repository diff-helper non-execution test.

Task 1: complete — `python3 -m unittest discover -s tests -v` → 13 tests passed. Pinned source, path restrictions, source filtering, seed provenance and atomic output implemented.

Task 2: complete — suite grew to 22 passing tests. Seed-only extraction, explicit model config and actual HTTP transport implemented. Observed an unclosed HTTPError response; a new assertion reproduced it (RED), then transport was changed to close the response.

Task 3 RED: scan tests initially fail on missing discover/scan interfaces. Implementing source retrieval loop and verdict evidence gate next.

Task 3: complete — 32 tests passed, including autonomous helper retrieval, unseen/fabricated citation rejection, unknown, limits and immutable commit reporting.

Task 4 RED: CLI tests fail on the missing demo module before command implementation. Synthetic fixtures are original demonstration code, not Linux or user work source.

Task 4: complete — 38 tests passed. The CLI learn→scan test uses a local HTTP model and real temporary Git repositories, retrieves a helper, writes the report, and verifies target source is unchanged. The prepare-only demo works without model configuration.

Task 5 in progress: fresh whole-project read-only review dispatched. Packaging and real-model synthetic demonstration are being checked separately from deterministic tests. First live attempt stopped before extraction at TLS verification: this Homebrew Python's default CA file is absent. The existing macOS CA bundle at /etc/ssl/cert.pem successfully verifies the configured endpoint; a retry uses SSL_CERT_FILE for that invocation, without disabling certificate checks.

Review corrections RED: 10 additional regression tests reproduce Git replace-object substitution, lazy fetch on partial clones, fully captured oversized Git output, malformed nested rule/envelope/URL input, off-window quote acceptance, filename terminal controls and tracked AppleDouble files. Review found five Important issue groups and no Critical findings. Original live demo completed with 1 violation, 3 safe, 1 unknown, but AppleDouble source metadata made coverage partial.

Review corrections: Git now disables replacements/lazy fetch/optional locks and enforces output limits during streaming, discarding stderr and reaping children on overflow/timeout. Missing-object ls-tree sizes can be BAD as well as -, so any nonnumeric size is explicitly skipped. Nested inputs and URLs receive clean errors; candidate quotes must occur in the candidate/citation intersection; progress filenames are escaped; demo metadata files are ignored. First full run passed 47/48; after handling BAD, the partial-clone regression passes. Final suite, clean staging installation and final synthetic run pending.

Packaging check: direct wheel build on this external filesystem failed because AppleDouble metadata introduced a second .dist-info entry. Verification will use a byte-for-byte source copy on the native filesystem with filesystem metadata excluded. README records this environment limitation.

Task 5 complete: fresh reviewer independently ran all 48 tests (12.054 s) and replayed all five reported issue groups; each fix confirmed, no remaining findings within that verification scope. Native-filesystem staging produced a clean wheel, installed into an isolated venv; console version/help, installed prepare-only demo and import from outside the source tree passed. All 9 packaged Python modules match current source bytes.

Final live run on the metadata-free synthetic Git fixture completed: 5/5 discovered candidates checked, 1 violation / 3 safe / 1 unknown, status needs_context, coverage.complete=true, expected exit 1. Extraction used 1 call and scan 12 calls; actual total usage was 14,043 input / 1,830 output tokens, with 7 source-tool calls. Full results, environment caveats and limits recorded in verification.md. No private-work fixtures or public publication.
