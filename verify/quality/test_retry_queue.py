"""Exercise OpenRouter failures through the production job loop and SQLite queue."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from server.app import Jobs
from server.model import generate, load_provider
from server.store import Store
from verify.quality.test_openrouter_reader import completion, entry


class RetryQueueTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        (self.path / "key").write_text("fixture")
        environment = patch.dict(os.environ, DEEPREAD_OPENROUTER_KEY_FILE=str(self.path / "key"),
                                DEEPREAD_ANSWER_PROVIDER="server.openrouter_reader:OpenRouterReader")
        environment.start()
        self.addCleanup(environment.stop)
        load_provider.cache_clear()
        self.addCleanup(load_provider.cache_clear)
        self.store = Store(self.path)

    def submit(self, name):
        return self.store.submit({"id": name, "thread_id": "thread-" + name, "question": name,
                                  "selection": {"book_id": "book", "anchor": name, "quote": name}})

    def start_worker(self, delays):
        jobs = Jobs(self.store, self.path, generate, workers=1)
        jobs.retry_delays = delays
        jobs.start()
        return jobs

    def await_status(self, name, status):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            turn = self.store.get_turn(name)
            if turn["status"] == status:
                return turn
            time.sleep(0.01)
        self.fail("last turn state: %s" % turn)

    def test_invalid_response_deferred_while_next_highlight_finishes_then_restarts(self):
        replies = [json.dumps({"data": [entry("demo:free")]}), "invalid",
                   json.dumps(completion("demo:free")), json.dumps(completion("demo:free"))]
        with patch("server.openrouter_reader._http", side_effect=[(200, r.encode()) for r in replies]):
            self.submit("first")
            self.submit("second")
            jobs = self.start_worker((60,))
            try:
                self.await_status("second", "done")
                saved = self.store.get_turn("first")
                self.assertEqual((saved["status"], saved["retry_count"]), ("pending", 1))
                self.assertEqual(self.submit("first")["retry_at"], saved["retry_at"])
            finally:
                jobs.close()
            self.store = Store(self.path)
            self.store.recover()
            with patch("server.store.time.time", return_value=saved["retry_at"]):
                jobs = self.start_worker((60,))
                try:
                    self.assertEqual(self.await_status("first", "done")["answer"], "这是测试正文。")
                    self.assertEqual(len(self.store.thread("thread-first")["turns"]), 1)
                finally:
                    jobs.close()

    def test_retries_are_bounded_and_auth_errors_are_terminal(self):
        replies = [TimeoutError(), TimeoutError(), (401, b"")]
        with patch("server.openrouter_reader._http", side_effect=replies) as upstream:
            self.submit("first")
            jobs = self.start_worker((0,))
            try:
                turn = self.await_status("first", "error")
                self.assertEqual(turn["retry_count"], 1)
                self.assertIn("自动重试", turn["error"])
                self.assertEqual(self.store.retry("first")["retry_count"], 0)
                jobs.wake()
                turn = self.await_status("first", "error")
                self.assertEqual(turn["retry_count"], 0)
                self.assertIn("401", turn["error"])
                self.assertEqual(upstream.call_count, 3)
            finally:
                jobs.close()
