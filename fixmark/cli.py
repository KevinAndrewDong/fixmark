import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .demo import create_demo
from .engine import learn, scan
from .errors import FixmarkError
from .model import ChatClient, load_config
from .repository import Repository
from .schema import read_rule, write_json


def report_exit_code(report):
    if report["summary"]["violation"]:
        return 1
    if report["summary"]["unknown"] or report["status"] != "complete":
        return 3
    return 0


def parser():
    root = argparse.ArgumentParser(prog="fixmark", description="Learn a checking rule from a fix; inspect sibling omissions with source evidence.")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("learn", help="Extract a rule from one confirmed fix commit")
    extract.add_argument("--repo", required=True)
    extract.add_argument("--commit", required=True)
    extract.add_argument("--out", required=True)
    check = commands.add_parser("scan", help="Find literal-anchor candidates and retrieve missing context")
    check.add_argument("--repo", required=True)
    check.add_argument("--rule", required=True)
    check.add_argument("--ref", default="HEAD")
    check.add_argument("--out", required=True)
    demo = commands.add_parser("demo", help="Create and optionally analyze a synthetic repository")
    demo.add_argument("--out-dir", required=True)
    demo.add_argument("--prepare-only", action="store_true", help="Create fixtures without calling any model")
    for command in (extract, check, demo):
        command.add_argument("--env-file", help="Read model settings without executing shell commands")
        command.add_argument("--quiet", action="store_true", help="Suppress progress on stderr")
    for command in (check, demo):
        command.add_argument("--max-candidates", type=int, default=20)
        command.add_argument("--max-turns", type=int, default=6)
    return root


def _print(value):
    print(json.dumps(value, ensure_ascii=True))


def _summary(report, path):
    return {"report": str(Path(path).resolve()), "status": report["status"],
            "summary": report["summary"],
            "coverage": {k: report["coverage"][k] for k in ("checked_candidates", "total_candidates", "complete")},
            "exit_code": report_exit_code(report)}


def main(argv=None):
    args = parser().parse_args(argv)

    def note(message):
        if not args.quiet:
            print(message, file=sys.stderr, flush=True)

    def progress(index, total, candidate):
        path = json.dumps(candidate["path"], ensure_ascii=True)
        note(f"Checking {index}/{total}: {path}:{candidate['start_line']}")

    try:
        if args.command == "demo":
            directory = Path(args.out_dir).expanduser().resolve()
            if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
                raise FixmarkError("Demo requires a new or empty output directory; existing contents are preserved.")
            client = None if args.prepare_only else ChatClient(load_config(args.env_file))
            fixture = create_demo(directory / "repository")
            write_json(directory / "fixture.json", fixture)
            if args.prepare_only:
                _print({"status": "prepared", **fixture})
                return 0
            repo = Repository(fixture["repo"])
            note("Extracting a rule from the synthetic fix...")
            rule = learn(repo, fixture["fix_commit"], client)
            write_json(directory / "rule.json", rule)
            report = scan(repo, rule, "HEAD", client, args.max_candidates, args.max_turns, progress)
            write_json(directory / "report.json", report)
            _print({**_summary(report, directory / "report.json"), "rule": str(directory / "rule.json"), "fixture": "synthetic"})
            return report_exit_code(report)
        if args.command == "learn":
            repo = Repository(args.repo)
            client = ChatClient(load_config(args.env_file))
            note("Extracting a rule from the confirmed fix...")
            rule = learn(repo, args.commit, client)
            write_json(args.out, rule)
            _print({"rule": str(Path(args.out).resolve()), "title": rule["title"],
                    "anchors": rule["anchors"], "model_calls": 1})
            return 0
        rule = read_rule(args.rule)
        repo = Repository(args.repo)
        client = ChatClient(load_config(args.env_file))
        report = scan(repo, rule, args.ref, client, args.max_candidates, args.max_turns, progress)
        write_json(args.out, report)
        _print(_summary(report, args.out))
        return report_exit_code(report)
    except FixmarkError as exc:
        print("Error: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError) as exc:
        print("Error: filesystem or text encoding failure; check input paths and UTF-8 source.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted; this run did not complete.", file=sys.stderr)
        return 130
