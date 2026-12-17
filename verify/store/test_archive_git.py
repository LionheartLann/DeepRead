"""Exercise the complete transport against a disposable bare Git origin."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from server import archive_git


def git(repo, *args):
    proc = subprocess.run(["git", "-c", "user.name=Reader", "-c", "user.email=reader@localhost",
                           "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
                          check=True, text=True, capture_output=True)
    return proc.stdout.strip()


def note(thread="thread-1"):
    return Path("Books/阅读访谈--0123456789ab") / (hashlib.sha256(thread.encode()).hexdigest() + ".md")


BODY = "<!-- deepread:begin -->\n原文解释\n<!-- deepread:end -->\n"
READABLE = note().with_name("条约仍在，共同行动的意愿却会改变.md")
MARKER = f"<!-- deepread:thread {note().stem} -->"
MARKED = BODY.replace("原文解释", MARKER + "\n原文解释")


class ArchiveGit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.remote = self.root / "private.git"
        self.remote.mkdir()
        git(self.remote, "init", "--bare", "-b", "main")
        self.repo = self.root / "vault"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "remote", "add", "origin", self.remote.as_uri())
        self.path = self.repo / note()
        self.path.parent.mkdir(parents=True)
        self.path.write_text(BODY)
        self.checked = 0

    def verify_local(self, _, url):
        self.assertEqual(url, self.remote.as_uri())
        self.checked += 1

    def sync(self):
        archive_git.sync(self.repo, verify_origin=self.verify_local)

    def clone(self):
        other = self.root / "other"
        git(self.root, "clone", self.remote.as_uri(), str(other))
        return other

    def test_publish_preserves_unrelated_staging_and_local_edits(self):
        (self.repo / "secrets.txt").write_text("private values")
        unrelated = self.repo / note("unmanaged")
        unrelated.write_text("我的普通笔记")
        git(self.repo, "add", "secrets.txt", str(unrelated))
        self.sync()
        self.assertEqual(self.checked, 2)
        self.assertEqual(len(git(self.remote, "ls-tree", "-r", "--name-only", "main").splitlines()), 1)
        self.assertEqual(git(self.remote, "show", f"main:{note()}"), BODY.rstrip())
        self.assertIn("secrets.txt", git(self.repo, "diff", "--cached", "--name-only"))
        self.assertEqual(len(git(self.repo, "diff", "--cached", "--name-only").splitlines()), 2)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%an"), "KOReader DeepRead")
        self.path.write_text(BODY + "我想再查一下泰国的例子。\n")
        self.sync()
        other = self.clone()
        self.assertEqual((other / note()).read_text(), self.path.read_text())
        self.assertFalse((other / "secrets.txt").exists())
        self.assertFalse((other / note("unmanaged")).exists())

    def test_pull_other_machine_edits(self):
        self.sync()
        other = self.clone()
        (other / note()).write_text(BODY + "来自另一台 Mac 的手记\n")
        git(other, "commit", "-am", "update")
        git(other, "push")
        self.sync()
        self.assertEqual(self.path.read_text(), (other / note()).read_text())

    def test_matching_private_ref_skips_fetch_but_still_publishes_pending_notes(self):
        self.sync()
        original = git(self.repo, "rev-parse", "HEAD")
        published = []
        run = archive_git._run

        def check(repo, *args, **kwargs):
            if args[0] == "gh":
                self.assertIn("repos/sample/notes/git/ref/heads/main", args)
                return subprocess.CompletedProcess(args, 0, json.dumps(
                    {"ref": "refs/heads/main", "type": "commit", "sha": original}).encode())
            if "ls-remote" in args or "fetch" in args:
                self.fail("A confirmed matching ref should need no Git download")
            if "push" in args:
                published.append(args[-1])
            return run(repo, *args, **kwargs)

        def prepare():
            self.path.write_text(BODY + "新增手记\n")

        with patch.object(archive_git, "_private_github", return_value="sample/notes") as private, \
                patch.object(archive_git, "_run", side_effect=check):
            archive_git.sync(self.repo)
            self.assertEqual(git(self.repo, "rev-parse", "HEAD"), original)
            archive_git.sync(self.repo, prepare=prepare)
            self.assertEqual(private.call_count, 3)  # two probes and the push
        self.assertEqual(published, [git(self.remote, "rev-parse", "main") + ":refs/heads/main"])
        self.assertEqual(git(self.remote, "show", f"main:{note()}"), self.path.read_text().strip())

    def test_ref_probe_failure_or_mismatch_still_fetches_remote_edits(self):
        self.sync()
        other = self.clone()
        run = archive_git._run
        for iteration in range(4):
            current = git(self.repo, "rev-parse", "HEAD")
            (other / note()).write_text(BODY + f"手记 {iteration}\n")
            git(other, "commit", "-am", "edit")
            git(other, "push")

            def check(repo, *args, **kwargs):
                if args[0] != "gh":
                    return run(repo, *args, **kwargs)
                if iteration == 0:
                    raise RuntimeError("no ref")
                result = {"ref": "refs/heads/main", "type": "commit", "sha": current}
                result.update([{}, {"sha": git(other, "rev-parse", "HEAD")},
                               {"ref": "refs/heads/other"}, {"type": "tag"}][iteration])
                return subprocess.CompletedProcess(args, 0, json.dumps(result).encode())

            with patch.object(archive_git, "_private_github", return_value="sample/notes"), \
                    patch.object(archive_git, "_run", side_effect=check):
                archive_git.sync(self.repo)
            self.assertEqual(self.path.read_bytes(), (other / note()).read_bytes())

    def test_migration_and_edits_across_two_checkouts(self):
        self.sync()
        other = self.clone()
        (other / note()).write_text(BODY + "来自另一台 Mac 的手记\n")
        archive_git.sync(other, verify_origin=self.verify_local)

        def migrate():
            # The callback must see edits fetched from the other checkout.
            old = self.path.read_text()
            self.path.rename(self.repo / READABLE)
            (self.repo / READABLE).write_text(old.replace(BODY, MARKED))

        # An ordinary Markdown file must not be published, even if it contains
        # the old begin/end lines.
        (self.path.parent / "普通笔记.md").write_text(BODY)
        archive_git.sync(self.repo, verify_origin=self.verify_local, prepare=migrate)
        archive_git.sync(other, verify_origin=self.verify_local)
        self.assertEqual(list((other / "Books").rglob("*.md")), [other / READABLE])
        self.assertEqual((other / READABLE).read_text(), MARKED + "来自另一台 Mac 的手记\n")
        hand_edit = (other / READABLE).read_text() + "我自己的手记\n"
        (other / READABLE).write_text(hand_edit)
        archive_git.sync(other, verify_origin=self.verify_local)
        self.sync()
        self.assertEqual((self.repo / READABLE).read_text(), hand_edit)
        (self.repo / READABLE).unlink()
        self.sync()
        self.assertEqual(git(self.remote, "ls-tree", "-r", "--name-only", "main"), "")

    def test_ignored_destination_cannot_publish_only_a_deletion(self):
        self.sync()
        (self.repo / ".git/info/exclude").write_text("*.md\n")
        self.path.rename(self.repo / READABLE)
        (self.repo / READABLE).write_text(MARKED)
        with self.assertRaisesRegex(ValueError, "忽略"):
            self.sync()
        self.assertEqual(git(self.remote, "show", f"main:{note()}"), BODY.strip())
        self.assertEqual((self.repo / READABLE).read_text(), MARKED)

    def test_readable_path_requires_one_matching_identity_between_markers(self):
        key = note().stem
        for body in (BODY, MARKED):
            self.assertEqual(archive_git.note_key(note().as_posix(), body.encode()), key)
        self.assertEqual(archive_git.note_key(READABLE.as_posix(), MARKED.encode()), key)
        self.assertIsNone(archive_git.note_key(note("different").as_posix(), MARKED.encode()))
        for body in (BODY, MARKED + MARKER, MARKER + "\n" + BODY, BODY + MARKER,
                     MARKED.replace(key, key[:-1]), MARKED.replace(key, key.upper()),
                     MARKED + "<!-- deepread:end -->"):
            with self.subTest(body=body):
                self.assertIsNone(archive_git.note_key(READABLE.as_posix(), body.encode()))
        for path in ("Other/hello.md", READABLE.with_name(".private.md"),
                     READABLE.parent / "subfolder/title.md", READABLE.with_suffix(".txt")):
            self.assertIsNone(archive_git.note_key(str(path), MARKED.encode()))

    def test_precommitted_readable_file_without_identity_is_not_pushed(self):
        (self.repo / READABLE).write_text(BODY)
        git(self.repo, "add", str(READABLE))
        git(self.repo, "commit", "-m", "unmanaged")
        with self.assertRaisesRegex(ValueError, "标记"):
            self.sync()
        self.assertEqual(git(self.remote, "branch", "--list"), "")

    def test_divergence_preserves_both_versions(self):
        self.sync()
        other = self.clone()
        (other / note()).write_text(BODY + "remote\n")
        git(other, "commit", "-am", "remote edit")
        git(other, "push")
        self.path.write_text(BODY + "local\n")
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.sync()
        self.assertEqual(self.path.read_text(), BODY + "local\n")
        git(self.repo, "commit", "-am", "local edit")
        with self.assertRaisesRegex(ValueError, "分叉"):
            self.sync()
        self.assertEqual(self.path.read_text(), BODY + "local\n")
        self.assertEqual(git(self.remote, "show", f"main:{note()}"), (BODY + "remote").strip())
        self.assertEqual(git(self.repo, "ls-files", "-u"), "")

    def test_preexisting_unrelated_outgoing_commit_and_public_remote_blocked(self):
        (self.repo / "secrets.txt").write_text("local only")
        git(self.repo, "add", "secrets.txt")
        git(self.repo, "commit", "-m", "private file")
        with self.assertRaisesRegex(ValueError, "以外"):
            self.sync()
        self.assertEqual(git(self.remote, "branch", "--list"), "")
        with self.assertRaisesRegex(ValueError, "github.com"):
            archive_git.sync(self.repo)
        git(self.repo, "remote", "set-url", "origin", "https://github.com/sample/notes.git")
        gh_result = subprocess.CompletedProcess([], 0,
            stdout=b'{"private":false,"visibility":"public","full_name":"sample/notes"}')
        run = archive_git._run

        def guarded(repo, *cmd, **kw):
            if cmd[0] == "gh":
                return gh_result
            if any(x in cmd for x in ("ls-remote", "fetch", "push")):
                self.fail("Unexpected transfer to a public remote")
            return run(repo, *cmd, **kw)
        with patch.object(archive_git, "_run", side_effect=guarded):
            with self.assertRaisesRegex(ValueError, "私有"):
                archive_git.sync(self.repo)

    def test_managed_deletion_and_conflicting_push_url(self):
        self.sync()
        self.path.unlink()
        self.sync()
        self.assertEqual(git(self.remote, "ls-tree", "-r", "--name-only", "main"), "")
        git(self.repo, "remote", "set-url", "--push", "origin", "https://example.invalid/repo")
        with self.assertRaisesRegex(ValueError, "唯一"):
            self.sync()


if __name__ == "__main__":
    unittest.main()
