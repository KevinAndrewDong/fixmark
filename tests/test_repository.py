import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixmark.errors import FixmarkError
from fixmark.repository import Repository
from tests.support import commit, git, make_fix


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root, self.fix = make_fix(Path(self.temp.name) / "repo")
        self.repo = Repository(self.root)

    def test_reads_real_fix_and_pinned_blob(self):
        seed = self.repo.fix(self.fix)
        self.assertEqual(seed["commit"], self.fix)
        self.assertIn("+    lease_release(item)", seed["diff"])
        self.assertIn("lease_acquire", seed["message"])
        excerpt = self.repo.read(self.fix, "seed.py", 1, 50)
        self.assertEqual(excerpt["end_line"], 5)
        self.assertEqual(len(excerpt["blob"]), 40)

    def test_search_is_literal_and_bounded(self):
        found = self.repo.search(self.fix, "lease_acquire(", 1)
        self.assertEqual(len(found["matches"]), 1)
        self.assertTrue(found["truncated"])
        self.assertEqual(self.repo.search(self.fix, ".*", 10)["matches"], [])

    def test_source_does_not_follow_worktree_mutations(self):
        pinned = self.repo.resolve("HEAD")
        (self.root / "seed.py").write_text("secret worktree modification\n")
        commit(self.root, "subsequent commit")
        self.assertIn("lease_acquire", self.repo.read(pinned, "seed.py", 1, 20)["text"])

    def test_rejects_traversal_absolute_path_and_oversized_window(self):
        for path in ["../seed.py", "/etc/passwd", "a/../seed.py", "./seed.py"]:
            with self.subTest(path=path), self.assertRaises(FixmarkError):
                self.repo.read(self.fix, path, 1, 10)
        with self.assertRaises(FixmarkError):
            self.repo.read(self.fix, "seed.py", 1, 10000)

    def test_rejects_git_option_as_ref(self):
        with self.assertRaises(FixmarkError):
            self.repo.resolve("--help")
        with self.assertRaises(FixmarkError):
            self.repo.resolve("does-not-exist")

    def test_excludes_symlinks_non_source_and_large_source(self):
        (self.root / "alias.py").symlink_to("seed.py")
        (self.root / ".env").write_text("SECRET=do-not-read")
        (self.root / "large.py").write_text("x" * (512 * 1024 + 1))
        ref = commit(self.root, "add excluded files")
        self.assertNotIn("alias.py", self.repo.files(ref))
        self.assertNotIn(".env", self.repo.files(ref))
        with self.assertRaises(FixmarkError):
            self.repo.read(ref, "alias.py", 1, 10)
        skips = {x["path"]: x["reason"] for x in self.repo.skipped(ref)}
        self.assertEqual(skips["alias.py"], "symlink")
        self.assertEqual(skips["large.py"], "file_too_large")

    def test_rejects_initial_commit_as_fix(self):
        parent = git(self.root, "rev-parse", self.fix + "^")
        with self.assertRaises(FixmarkError):
            self.repo.fix(parent)

    def test_diff_never_executes_repository_helper(self):
        marker = self.root / "helper-ran"
        helper = self.root / "diff-helper"
        helper.write_text("#!/bin/sh\ntouch '" + str(marker) + "'\n")
        helper.chmod(0o755)
        git(self.root, "config", "diff.external", str(helper))
        git(self.root, "config", "diff.custom.textconv", str(helper))
        (self.root / ".gitattributes").write_text("*.py diff=custom\n")
        self.assertIn("lease_release", self.repo.fix(self.fix)["diff"])
        self.assertFalse(marker.exists())

    def test_seed_patch_ignores_uncommitted_and_external_attributes(self):
        original = self.repo.fix(self.fix)
        for attributes in (self.root / '.gitattributes', self.root / '.git' / 'info' / 'attributes'):
            with self.subTest(attributes=attributes.name):
                attributes.write_text('*.py -diff\n')
                self.assertEqual(self.repo.fix(self.fix), original)
                attributes.unlink()

    def test_replacement_objects_cannot_change_reported_source(self):
        original = self.repo.read(self.fix, "seed.py", 1, 20)
        replacement = self.root / "replacement.txt"
        replacement.write_text("replacement source must not be reported\n")
        blob = git(self.root, "hash-object", "-w", str(replacement))
        git(self.root, "replace", original["blob"], blob)
        actual = Repository(self.root).read(self.fix, "seed.py", 1, 20)
        self.assertEqual(actual, original)

    def test_missing_promisor_objects_are_not_fetched(self):
        git(self.root, "config", "uploadpack.allowFilter", "true")
        clone = Path(self.temp.name) / "partial-clone"
        git(self.root, "clone", "--filter=blob:none", "--no-checkout", self.root.as_uri(), str(clone))
        pack_dir = clone / ".git" / "objects" / "pack"
        before = {p.name: p.stat().st_size for p in pack_dir.iterdir()}
        with self.assertRaises(FixmarkError):
            Repository(clone).read(self.fix, "seed.py", 1, 20)
        self.assertEqual({p.name: p.stat().st_size for p in pack_dir.iterdir()}, before)

    def test_git_output_limit_stops_process_before_it_finishes(self):
        tools = Path(self.temp.name) / "tools"
        tools.mkdir()
        marker = Path(self.temp.name) / "finished-unbounded-output"
        helper = tools / "git"
        helper.write_text(
            "#!" + sys.executable + "\nimport sys\nfrom pathlib import Path\n"
            "sys.stdout.buffer.write(b'x' * (16 * 1024 * 1024))\n"
            "sys.stdout.buffer.flush()\nPath(" + repr(str(marker)) + ").write_text('finished')\n")
        helper.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(tools) + os.pathsep + os.environ.get("PATH", "")}):
            with self.assertRaisesRegex(FixmarkError, "byte limit"):
                self.repo._git("test-output", limit=1024)
        self.assertFalse(marker.exists(), "Git output was fully consumed before enforcing the limit")
