# Fixmark MVP implementation plan

Spec: [design.md](design.md). Execute inline in this new, isolated project. User requested an initial MVP and passing basic tests; routine implementation choices are delegated. No publication or changes to existing repositories.

## Global constraints

Python >=3.11, no runtime dependencies. Unittest tests first, observe RED then GREEN. Read-only pinned Git source; explicit model configuration. No private-work fixtures. Keep unknown and partial scans visible. Record verification in progress.md. Do not invent performance or product advantage claims.

## Task 1: Immutable source and rule contracts

Interfaces: `Repository(path)`, `.resolve(ref)`, `.fix(ref)`, `.files(ref)`, `.read(ref,path,start,end)`, `.search(ref,query,limit)`; `validate_rule(data)`; `write_json(path,data)`.

1. Add temporary-Git tests for reading a real fix, literal search, source-only paths, symlink/traversal rejection, bad refs and commit immutability.
2. Run `python3 -m unittest discover -s tests -v`; expected missing implementation failures.
3. Implement repository access, bounded reads, validated rule and atomic JSON output. Add rule tests rejecting invented seed citations and modified digests. Re-run; expected PASS.

## Task 2: Model transport and extraction

Interfaces: `ChatClient(config).complete(messages)` returns JSON content and optional usage; `learn(repo,commit,client)` returns validated Rule v1.

1. Add local-HTTP tests for endpoint/auth/request shape, bad HTTP/JSON, credentials redaction; extraction tests ensure only seed material reaches the model and evidence is checked.
2. Observe failures, implement OpenAI-compatible transport, safe environment-file parser, prompts and extraction. Re-run; expected PASS.

## Task 3: Candidate discovery and autonomous context

Interfaces: `scan(repo,rule,ref,client,max_candidates,max_turns)` returns report with per-candidate judgments, source trace, coverage and usage; structured action loop (`search`, `read_file`, `list_files`, `verdict`).

1. Add tests proving a model can request a helper itself and cite that retrieved source; reject unseen/fabricated evidence; preserve missing context and iteration limits.
2. Observe failures, implement literal anchor discovery with merged windows, read-only tool dispatch, evidence gate, honest coverage and usage counters. Re-run; expected PASS.

## Task 4: CLI and reproducible demo

Interfaces: `main(argv=None) -> int`; installed `fixmark` and `python -m fixmark`; `create_demo(path)` creates only a new or empty directory and returns seed SHA.

1. Add CLI subprocess and local-HTTP end-to-end tests for learn→scan, exit codes, malformed config, prepare-only demo and source unchanged.
2. Observe failures, implement commands, packaging and README. Run all tests; expected PASS. Install into a temporary environment and verify console entry point.

## Task 5: Final verification

1. Run real-model synthetic demo with existing credential file passed explicitly; save redacted outputs and measured usage. If unavailable, label that check unverified, never replace it with the fake HTTP test.
2. Fresh reviewer checks complete project against spec, tests and boundary risks. Fix substantive findings with reproducing tests, then run the full suite.
3. Record exact commands/results and limitations in docs/verification.md. Goal is complete only when the implemented CLI and basic tests pass.

## Review focus

Git option injection / traversal / symlinks; untrusted model and source content; fabricated or unseen citations; zero candidates and partial coverage; HTTP failures and missing usage. Each has tests above. Static evidence validation does not establish semantic correctness, and the source-window heuristic can miss variants.
