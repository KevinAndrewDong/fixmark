# Contributing

Fixmark is experimental. A small, reproducible counterexample is especially useful: a synthetic fix, sibling source, expected behavior, actual rule/report, and the missing contract or evidence. Remove private code and credentials before sharing.

1. Run `python3 -m unittest discover -s tests -v` with Python 3.11+ and Git. Tests need no API key.
2. Keep runtime dependencies at zero. Put evaluation machinery under `examples/`, outside the installed package.
3. For behavior changes, add a regression that fails for the original behavior and exercise the real Git/HTTP boundary when relevant. Preserve read-only, pinned-source behavior and visible incomplete coverage.
4. Keep labels and runtime witnesses outside the model-readable fixture tree. Publish ties, losses, unknowns and missing usage; do not change a case to improve a score.
5. Update English/Chinese instructions when user-facing behavior changes. Include commands and actual results in your pull request.

The [12-case suite](examples/README.md) is a development suite. New independent cases are welcome; reusing and tuning against this suite does not make it a held-out benchmark. API-funded runs are optional and should record model, prompts, commit IDs and actual usage.

By contributing, you agree to license your contribution under [MIT](LICENSE).
