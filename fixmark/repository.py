"""Bounded, read-only access to an immutable Git tree; no worktree reads."""

import hashlib
import os
import selectors
import subprocess
import time
from functools import lru_cache
from pathlib import Path, PurePosixPath

from .errors import FixmarkError

SOURCE_EXTENSIONS = {
    ".py", ".pyi", ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh",
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".rs", ".go", ".java", ".kt",
    ".cs", ".rb", ".sh", ".swift", ".scala", ".php",
}
MAX_FILE_BYTES = 512 * 1024
MAX_TREE_BYTES = 8 * 1024 * 1024
MAX_SOURCE_FILES = 2000
MAX_WINDOW_LINES = 200
MAX_WINDOW_CHARS = 24000
MAX_DIFF_BYTES = 64 * 1024


class Repository:
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self._trees = {}
        self._skips = {}
        if not self.path.is_dir():
            raise FixmarkError("Repository directory does not exist.")
        top = self._git("rev-parse", "--show-toplevel").decode().strip()
        if Path(top).resolve() != self.path:
            raise FixmarkError("--repo must name the Git repository root.")

    def _git(self, *args, limit=MAX_TREE_BYTES):
        try:
            # cat-file and ls-tree do not apply filters. diff explicitly opts out.
            with subprocess.Popen(
                ["git", "--no-pager", "--no-replace-objects", "--no-lazy-fetch",
                 "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(self.path), *args],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            ) as process:
                data = bytearray()
                deadline = time.monotonic() + 30
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(process.stdout, selectors.EVENT_READ)
                        while True:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0 or not selector.select(remaining):
                                raise subprocess.TimeoutExpired("git read", 30)
                            chunk = os.read(process.stdout.fileno(), min(65536, limit + 1 - len(data)))
                            if not chunk:
                                break
                            data.extend(chunk)
                            if len(data) > limit:
                                raise FixmarkError("Git output exceeds the supported byte limit; narrow the repository or fix.")
                    status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
                    if status:
                        raise FixmarkError("Git read failed; check the repository, revision, locally available objects and Git --no-lazy-fetch support.")
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FixmarkError("Git could not complete this read.") from exc
        return bytes(data)

    def resolve(self, ref):
        if not isinstance(ref, str) or not ref or ref.startswith("-") or "\x00" in ref or len(ref) > 256:
            raise FixmarkError("Invalid Git revision.")
        return self._git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()

    def fix(self, ref):
        ref = self.resolve(ref)
        parents = self._git("rev-list", "--parents", "-n", "1", ref).decode().split()[1:]
        if len(parents) != 1:
            raise FixmarkError("A fix must have exactly one parent; root and merge seeds are unsupported in v1.")
        # Read tracked attributes from the seed, never the mutable worktree.
        # --text also overrides -diff in untracked .git/info/attributes.
        diff = self._git("--attr-source=" + ref, "diff", "--no-ext-diff", "--no-textconv",
                         "--text", "--no-color", "--unified=10",
                         parents[0], ref, "--", limit=MAX_DIFF_BYTES).decode("utf-8", errors="strict")
        if not diff.strip():
            raise FixmarkError("The selected commit has no patch.")
        return {
            "commit": ref, "parent": parents[0],
            "message": self._git("show", "-s", "--format=%B", ref, limit=16384).decode("utf-8").strip(),
            "diff": diff, "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(),
        }

    def _tree(self, ref):
        ref = self.resolve(ref)
        if ref not in self._trees:
            entries, skipped = {}, []
            data = self._git("ls-tree", "-r", "-l", "-z", "--full-tree", ref)
            for entry in data.split(b"\0"):
                if not entry:
                    continue
                raw_meta, raw_path = entry.split(b"\t", 1)
                path = raw_path.decode("utf-8", errors="surrogateescape")
                mode, kind, sha, size = raw_meta.decode().split()
                reason = None
                if mode == "120000":
                    reason = "symlink"
                elif kind != "blob":
                    reason = "submodule"
                elif PurePosixPath(path).suffix.lower() not in SOURCE_EXTENSIONS:
                    reason = "unsupported_extension"
                elif not size.isdecimal():
                    reason = "source_read_error"
                elif int(size) > MAX_FILE_BYTES:
                    reason = "file_too_large"
                elif len(entries) >= MAX_SOURCE_FILES:
                    reason = "source_file_limit"
                if reason:
                    skipped.append({"path": path, "reason": reason})
                else:
                    entries[path] = sha
            self._trees[ref], self._skips[ref] = entries, skipped
        return self._trees[ref]

    def files(self, ref):
        return sorted(self._tree(ref))

    def skipped(self, ref):
        ref = self.resolve(ref)
        self._tree(ref)
        return list(self._skips[ref])

    @lru_cache(maxsize=64)
    def _content(self, ref, path):
        if not isinstance(path, str) or not path or "\x00" in path or "\\" in path:
            raise FixmarkError("Invalid source path.")
        p = PurePosixPath(path)
        if p.is_absolute() or str(p) != path or any(part in {"..", "."} for part in p.parts):
            raise FixmarkError("Source paths must be normalized repository-relative paths.")
        entries = self._tree(ref)
        if path not in entries:
            raise FixmarkError("Path is not a supported, regular source file in this Git tree.")
        raw = self._git("cat-file", "blob", entries[path], limit=MAX_FILE_BYTES)
        try:
            if b"\0" in raw:
                raise ValueError("binary")
            text = raw.decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            issue = {"path": path, "reason": "non_text_source"}
            if issue not in self._skips[ref]:
                self._skips[ref].append(issue)
            raise FixmarkError("Source is binary or not UTF-8.") from exc
        return entries[path], text.splitlines(keepends=True)

    def read(self, ref, path, start=1, end=100):
        ref = self.resolve(ref)
        if not isinstance(path, str):
            raise FixmarkError("Source path must be a string.")
        if type(start) is not int or type(end) is not int or start < 1 or end < start or end - start + 1 > MAX_WINDOW_LINES:
            raise FixmarkError("read_file requires 1-based lines and at most 200 lines per window.")
        blob, lines = self._content(ref, path)
        if start > len(lines):
            raise FixmarkError("Requested start line exceeds the source file length.")
        end = min(end, len(lines))
        text = "".join(lines[start - 1:end])
        if len(text) > MAX_WINDOW_CHARS:
            raise FixmarkError("Source window exceeds 24000 characters; request fewer lines.")
        return {"path": path, "blob": blob, "start_line": start, "end_line": end, "text": text}

    def search(self, ref, query, limit=30):
        ref = self.resolve(ref)
        if not isinstance(query, str) or not query.strip() or len(query) > 200 or "\n" in query:
            raise FixmarkError("search requires a nonempty literal query of at most 200 characters.")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise FixmarkError("search limit must be between 1 and 100.")
        matches = []
        for path in self.files(ref):
            try:
                blob, lines = self._content(ref, path)
            except FixmarkError:
                continue
            for number, line in enumerate(lines, 1):
                if query in line:
                    if len(matches) >= limit:
                        return {"matches": matches, "truncated": True}
                    matches.append({"path": path, "blob": blob, "line": number,
                                    "text": line[:1000], "text_truncated": len(line) > 1000})
        return {"matches": matches, "truncated": False}
