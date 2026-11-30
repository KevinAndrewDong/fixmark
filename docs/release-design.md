# Fixmark v0.1.0 release design

The user requested verification, complete examples, a new open-source repository,
and the first submitted version. Continue the existing Python CLI and MIT license.
The implementation choices below are the agent's decisions within that request.

## Release acceptance

1. Existing engineering tests pass, and new reproducibility/evaluation boundaries
   have regression tests. A fresh reviewer executes high-risk checks in a separate
   native-filesystem snapshot before publication.
2. The lease example is complete: reproducible seed/target Git history, expected
   outcomes, a source-backed real-model report, commands, and limitations.
3. A development comparison uses 12 original lease-lifecycle variants, with labels
   outside the model-readable repository. Both arms receive the same candidate,
   pinned source, model, read tools, and six-turn budget. One arm receives the seed
   message/diff; the other receives one rule extracted from only that seed. Alternate
   arm order by candidate. Save per-case evidence and actual usage. This isolates
   judgment given fixed candidates, not candidate discovery or generalization.
4. Runtime witnesses exercise normal/exceptional reads and branch choices for
   known cases; safe cases must leave no live lease, violations must have a leaking
   execution. Unknown cases intentionally lack external ownership/caller contracts.
   Neither source nor prompts expose the expected labels. The suite is authored
   for this release and is not an independent benchmark or proof of superiority.
5. Publish a clean source tree, English README plus Chinese guide, MIT license,
   contribution guidance, secret-free config template, CI, examples and release
   notes to the authenticated user's new public `fixmark` repository. Commit
   the verified source, tag `v0.1.0`, push and verify remote state and CI.

## Changes

- Make demo commit metadata and Git object format deterministic without changing
  global configuration. Preserve the new/empty-directory guard.
- Add a standalone example/comparison script; keep research machinery outside the
  runtime package. No new runtime dependencies or CLI subcommands are needed.
- Publish actual reports after removing machine-specific paths and configuration;
  include source and prompt provenance so recorded output can be checked.
- Build/install the final wheel from a clean native-filesystem snapshot; verify
  the installed command outside the source directory.

The source remains read-only during scanning. All examples are original synthetic
code. No user work repositories, private source, API keys or local credential paths
are published. First release remains experimental; a tie or loss in the comparison
must be reported as such and must not be hidden by changing the test cases.
