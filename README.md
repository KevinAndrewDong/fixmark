# Fixmark

**Every fix leaves a mark.**

Turn a confirmed fix into a reusable checking rule, then inspect sibling code with source evidence.

[中文](README.zh-CN.md) · [Recorded examples](examples/README.md) · [Contributing](CONTRIBUTING.md)

A fix often repairs one occurrence of a mistake. Fixmark saves the lesson as a portable JSON rule and uses it to review other occurrences: retrieve helper definitions, inspect exit paths, and return `violation`, `safe`, or `unknown` with Git blobs, line numbers and exact quotes.

```text
confirmed fix → seed-only rule extraction → literal-anchor candidates
              → source retrieval → evidence-checked report
```

For example, a fix adds `finally: lease_release(item)` to a reader. A sibling writer already has a `finally` block, but returns before entering it. Fixmark can follow `can_use()` and point to the leaking branch. The [recorded run](examples/README.md) also includes an incorrect judgment about cross-call ownership; evidence validation does not establish that reasoning is correct.

Experimental Python CLI. Python 3.11+, Git, no third-party runtime dependencies. Model calls use a Chat Completions-compatible endpoint. Scans read a pinned Git commit; they do not execute or edit the target source.

## Try without an API key

```bash
git clone https://github.com/KevinAndrewDong/fixmark.git
cd fixmark
python3 -m fixmark demo --out-dir /tmp/fixmark-demo --prepare-only
```

This creates an original synthetic Git repository and `fixture.json`, without calling a model. Use a new or empty output directory each time; existing contents are preserved. Git must support `git --no-lazy-fetch --version`.

## Install and run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/fixmark --help
```

Configure the endpoint in your environment, or copy [.env.example](.env.example) to a private file and pass `--env-file /path/to/models.env`:

```bash
export MODEL_BASE_URL=https://api.openai.com/v1
export MODEL_NAME=your-model
export MODEL_API_KEY=your-key
.venv/bin/fixmark demo --out-dir /tmp/fixmark-live
```

Source excerpts and the seed diff are sent to the configured model service. A local endpoint may use an empty key. Env files are parsed as data, without shell expansion. Configuration aliases and limits are in [configuration.md](docs/configuration.md).

To reuse a confirmed fix in a repository you choose:

```bash
fixmark learn --repo /path/to/repo --commit FIX_SHA --out /tmp/rule.json
fixmark scan --repo /path/to/repo --rule /tmp/rule.json --ref HEAD --out /tmp/report.json
```

Use `.venv/bin/fixmark` if the virtual environment is not activated. `learn` accepts a single-parent fix commit with a diff up to 64 KiB. It sees the seed message and diff, plus commit/parent IDs and the diff digest; no target source or labels are supplied. `scan` receives the extracted rule and target source; it does not resend the seed patch to the checking model. A rule is an inspectable file you can version and reuse across scans.

## Read the result

`report.json` records judgments in `results`, quotes and Git blob IDs in `evidence`, retrieval in `trace`, checked/unchecked candidates in `coverage`, and actual calls, scan wall time and provider-reported tokens in `metrics`. Missing token usage is `null`. Each result has a `review_status`: `complete`, `invalid_verdict`, `source_unavailable` or `budget_exhausted`. A valid explicit `unknown` can be complete; a missing final judgment cannot.

| Exit code | Meaning |
| --- | --- |
| 0 | Complete scan of enumerated candidates, no violations or unknowns |
| 1 | At least one violation; also inspect coverage and unknowns |
| 2 | Configuration, input, API or filesystem error |
| 3 | No violation, but unknowns, no candidates, or incomplete coverage |

Finding a violation returns **1**, which is an expected analysis result. A `safe` judgment applies to one candidate under the supplied rule. It does not certify the repository.

## What is measured

The [development comparison](examples/README.md) gives two arms the same 12 original candidates, pinned source, model, tools and six-turn budget: the raw fix versus a seed-only extracted rule. Expected labels and executable witnesses remain outside the model-readable repository. Actual reports, prompts and responses are included, including errors and disagreements.

This small, author-written suite measures judgment given fixed candidates. It is not an independent benchmark, a discovery evaluation, or evidence of generalization. See the recorded results before drawing conclusions about extraction value.

## Boundaries

- Candidate discovery uses literal anchors. Aliases, wrappers and unrelated implementations can be missed; this is not whole-program analysis.
- Exact-quote validation checks that evidence was read and matches pinned source. It cannot prove semantic correctness. Missing context and rejected evidence produce `unknown`.
- Default limits are 20 candidates and six model turns per candidate, not a latency promise. Size, encoding and count limits can leave coverage incomplete.
- Target repository hooks, external diff/textconv, replacement objects and implicit object fetching are disabled. Symlinks and submodules are not followed. Git reads and HTTP messages have size limits.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m examples.lease_lifecycle --out-dir /tmp/fixmark-cases --prepare-only
```

Tests use real temporary Git repositories and local HTTP servers; no API key is needed. [Release verification](docs/release-verification.md) separates engineering checks from model judgments. Contributions and reproducible counterexamples are welcome. [MIT](LICENSE).
