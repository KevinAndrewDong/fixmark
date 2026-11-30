# Fixmark First Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verify the MVP, provide complete reproducible cases, and publish the first open-source version.

**Architecture:** Keep the standard-library Python CLI. Put the synthetic corpus and paired comparison runner under `examples/`; share the existing read tools and evidence validator, with labels inaccessible to those tools. Publish only sanitized, reproducible fixtures and measured results.

**Tech Stack:** Python >=3.11, Git, unittest, setuptools, GitHub Actions, gh CLI for repository/release operations unavailable in the connector.

**Spec:** [../../release-design.md](../../release-design.md).

## Global Constraints

- Python >=3.11; no runtime dependencies; MIT license.
- Original synthetic source only; no changes to user work repositories.
- Both comparison arms use the same fixed 12 candidates and six-turn budget.
- Expected labels and runtime witnesses stay outside the model-readable Git tree.
- Actual counts/usage only; unknown, missing usage and incomplete runs remain visible.

## Review Focus

- Deterministic fixture generation must ignore ambient Git identities/dates and preserve nonempty destinations.
- Labels, extraction output and raw seed must not leak into the wrong comparison arm.
- A failing witness or incomplete pair must not produce a successful comparison.
- Public artifacts must not contain local paths, credentials, metadata sidecars or fabricated performance claims.
- Wheel installation and documented commands must work from a clean checkout outside the source directory.

## Task 1: Reproducible example and comparison

**Files:** Modify `fixmark/demo.py`; create `examples/lease_lifecycle.py`, `tests/test_examples.py`; extend `tests/test_cli.py`.

**Interfaces:** `create_demo(path)` keeps its existing return shape; `prepare_suite(path)` returns repository/seed/target/candidates and runs witnesses; `comparison_rules(seed, extracted)` returns isolated baseline/extracted payloads; `run_comparison(directory, client)` returns a complete paired result with provenance and metrics.

- [x] Write tests for deterministic Git history, known-case witnesses, no labels in Git, arm separation, missing usage and incomplete pair rejection.
- [x] Run new tests and observe meaningful failures.
- [x] Implement deterministic metadata and the standalone comparison/example runner.
- [x] Run the suite; then run real-model demo and fixed-candidate comparison, preserving raw outputs and measured usage.

## Task 2: Public documentation and CI

**Files:** Rewrite `README.md`; create `README.zh-CN.md`, `CONTRIBUTING.md`, `.env.example`, `.github/workflows/ci.yml`, `examples/README.md`, `examples/recorded/`, `CHANGELOG.md`; update `pyproject.toml` project URLs.

- [x] Write complete install, no-key demo, live run and source-evidence walkthroughs, plus clear limitations and data flow.
- [x] Record both comparison outcomes and actual run provenance without local paths or secrets; include machine-checkable outputs and reproduction commands.
- [x] Configure CI to test supported Python versions and smoke-test wheel installation.
- [x] Verify links, metadata, build and documented commands in a clean native-filesystem snapshot.

## Task 3: Verification and public first version

**Files:** Create `docs/release-verification.md`; review the entire publishable snapshot.

- [x] Run all tests and runtime witnesses; obtain fresh independent execution of high-risk boundaries in an isolated snapshot and fix Important findings.
- [x] Check the exact publication file manifest and hashes; inspect for credentials and machine-specific data.
- [x] Commit the verified source, create the public repository, push the first commit and `v0.1.0` tag using existing user authorization.
- [x] Verify remote commit/tag, public visibility, example artifacts and CI. Mark the goal complete only after all required evidence exists.

Publication evidence: [release verification](../../release-verification.md#published-version). These completion checkboxes were updated after the immutable release tag was published.
