"""JSON contracts and literal provenance checks (not semantic proof)."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from .errors import FixmarkError


def _string(value, name, maximum=16000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise FixmarkError(f"{name} must be a nonempty string within {maximum} characters.")
    return value


def _strings(value, name, required=False, maximum=20):
    if not isinstance(value, list) or len(value) > maximum or (required and not value):
        raise FixmarkError(f"{name} must be a bounded list" + (" with at least one item." if required else "."))
    for item in value:
        _string(item, name, 2000)
    return value


def make_rule(seed, extracted):
    if not isinstance(extracted, dict):
        raise FixmarkError("Extraction must return a JSON object.")
    rule = {key: extracted.get(key) for key in (
        "title", "rule", "applies_when", "anchors", "exceptions", "uncertainties", "evidence")}
    rule.update({"version": 1, "kind": "fixmark.rule", "source": dict(seed)})
    return validate_rule(rule)


def validate_rule(rule):
    if not isinstance(rule, dict) or rule.get("version") != 1 or rule.get("kind") != "fixmark.rule":
        raise FixmarkError("Unsupported rule format; expected Fixmark rule v1.")
    _string(rule.get("title"), "title", 240)
    _string(rule.get("rule"), "rule")
    for key in ("applies_when", "anchors", "exceptions", "uncertainties"):
        _strings(rule.get(key), key, required=key in {"anchors", "applies_when"})
    if any(len(a) > 200 or "\n" in a for a in rule["anchors"]):
        raise FixmarkError("anchors must be literal single-line queries of at most 200 characters.")
    seed = rule.get("source")
    if not isinstance(seed, dict):
        raise FixmarkError("Rule is missing seed provenance.")
    for key in ("commit", "parent", "message", "diff", "diff_sha256"):
        _string(seed.get(key), "source." + key, 100000)
    if hashlib.sha256(seed["diff"].encode()).hexdigest() != seed["diff_sha256"]:
        raise FixmarkError("Seed diff digest mismatch.")
    evidence = rule.get("evidence")
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 20:
        raise FixmarkError("Rule must include 1–20 seed citations.")
    for item in evidence:
        if not isinstance(item, dict) or item.get("source") not in ("message", "diff"):
            raise FixmarkError("Rule citation source must be message or diff.")
        quote = _string(item.get("quote"), "evidence.quote")
        if quote not in seed[item["source"]]:
            raise FixmarkError("Rule citation is absent from the seed input.")
    return rule


def read_rule(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise FixmarkError("Rule JSON exceeds 256 KiB.")
        return validate_rule(json.loads(raw))
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        raise FixmarkError("Could not read a valid rule JSON file.") from exc


def write_json(path, value):
    path = Path(path).expanduser()
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                         prefix=".fixmark-", delete=False) as stream:
            temp = stream.name
            json.dump(value, stream, ensure_ascii=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except OSError as exc:
        raise FixmarkError("Could not write output JSON; check destination permissions.") from exc
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)
