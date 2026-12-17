import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from server.archive import configured_worker, note_path
from server.store import Store


class LocalArchive(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name).resolve()
        self.store = Store(self.data)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("DEEPREAD_NOTES_DIR", None)

    def answer(self, turn_id, parent=None):
        body = dict(id=turn_id, thread_id="t", mode="ask", question=f"Question {turn_id}",
                    parent_id=parent)
        if not parent:
            body["selection"] = dict(book_id="b", title="A lamp at sea", anchor="p12", quote="Beacon")
        self.store.submit(body)
        self.store.claim()
        self.store.finish(turn_id, {"answer": f"Answer {turn_id}"})

    def test_local_archive_without_git_survives_restart_and_rename(self):
        self.answer("first")
        notes = self.data / "notes"
        with patch("server.archive_git.sync", side_effect=AssertionError("unexpected git sync")):
            worker = configured_worker(self.store, self.data)
            worker.run_once()
            path = note_path(notes, "t")
            self.assertEqual(path.name, "Question first.md")
            renamed = path.rename(path.with_name("My title.md"))
            renamed.write_text(renamed.read_text().replace("Answer first", "My correction") + "My notes\n")
            self.answer("second", "first")
            restarted = configured_worker(self.store, self.data)
            restarted.run_once()
            restarted.run_once()
        self.assertEqual(list(notes.rglob("*.md")), [renamed])
        updated = renamed.read_text()
        self.assertIn("My correction", updated)
        self.assertEqual(updated.count("Answer second"), 1)
        self.assertTrue(updated.endswith("My notes\n"))

    def test_worker_archives_live_and_drains_before_exit(self):
        worker = configured_worker(self.store, self.data)
        worker.thread.start()
        try:
            self.answer("first")
            deadline = time.monotonic() + 6
            while not note_path(worker.repo, "t") and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertIn("Answer first", note_path(worker.repo, "t").read_text())
            self.answer("second", "first")
        finally:
            worker.close()
        self.assertIn("Answer second", note_path(worker.repo, "t").read_text())
        restarted = configured_worker(self.store, self.data)
        self.assertEqual(restarted.state["status"], "synced")
        self.assertEqual(restarted.state["cursor"], self.store.listing()["cursor"])

    def test_existing_git_configuration_stays_private_unless_explicitly_overridden(self):
        repo = self.data / "git"
        config = self.data / "archive.json"
        config.write_text(json.dumps({"repo": str(repo)}))
        worker = configured_worker(self.store, self.data)
        self.assertEqual(worker.mode, "git")
        with self.assertRaises(ValueError):
            worker.run_once()
        override = self.data / "local"
        with patch.dict(os.environ, DEEPREAD_NOTES_DIR=str(override)):
            local = configured_worker(self.store, self.data)
            self.answer("first")
            local.run_once()
            self.assertEqual(local.mode, "local")
            self.assertIn("Answer first", note_path(override, "t").read_text())
        self.assertFalse(repo.exists())
        self.assertEqual(configured_worker(self.store, self.data).mode, "git")

    def test_cli_selects_local_subfolder_and_ignores_other_book_directories(self):
        folder = self.data / "My vault" / "DeepRead"
        subprocess.run([sys.executable, "-B", "-m", "server.archive", "--local", str(folder),
                        "--data-dir", str(self.data)], check=True, capture_output=True)
        sibling = folder / "Books" / "Unrelated"
        sibling.mkdir(parents=True)
        (sibling / "note.md").write_text("Private")
        self.answer("first")
        worker = configured_worker(self.store, self.data)
        worker.run_once()
        self.assertEqual(worker.mode, "local")
        self.assertIn("Answer first", note_path(folder, "t").read_text())
        self.assertEqual((sibling / "note.md").read_text(), "Private")
        self.assertFalse((self.data / "notes").exists())
