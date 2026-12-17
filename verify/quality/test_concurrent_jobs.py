"""Verify queuing and cancellation while model responses are held back."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import ExitStack
import os
from queue import Empty, Queue
import tempfile
import threading
import unittest
from unittest.mock import patch

from server.app import service
from server.model import RetryableModelError
from server.store import APIError


class ConcurrentJobs(unittest.TestCase):
    def start(self, provider):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        self.started = Queue()
        self.release = {name: threading.Event() for name in "abcd"}

        def generate(selection, history, question, mode, data_dir):
            self.started.put(question)
            if not self.release[question].wait(timeout=5):
                raise ValueError("test model was not released")
            if question == "d":
                raise RetryableModelError("busy")
            return {"answer": "answer-" + question}

        with patch.dict(os.environ, DEEPREAD_ANSWER_PROVIDER=provider):
            self.server = stack.enter_context(service("127.0.0.1", 0, directory, generate))
        for gate in self.release.values():
            stack.callback(gate.set)

    def submit(self, name):
        result = self.server.store.submit({"id": name, "thread_id": "t-" + name, "question": name,
                                           "selection": {"book_id": "book", "anchor": name, "quote": name}})
        self.server.jobs.wake()
        return result

    def test_three_in_flight_and_replay_does_not_duplicate(self):
        self.start("server.openrouter_reader:OpenRouterReader")
        for name in "abc":
            self.submit(name)
            self.assertEqual(self.started.get(timeout=2), name)
        self.assertEqual(self.submit("a")["status"], "running")
        self.submit("d")
        with self.assertRaises(Empty):
            self.started.get(timeout=0.15)
        with ThreadPoolExecutor(max_workers=1) as waiter:
            pending = waiter.submit(self.server.jobs.wait_for_turn, "a")
            self.release["b"].set()
            self.assertEqual(self.started.get(timeout=2), "d")
            self.assertEqual(self.server.store.get_turn("b")["answer"], "answer-b")
            with self.assertRaises(TimeoutError):
                pending.result(timeout=0.15)
            self.release["a"].set()
            self.assertEqual(pending.result(timeout=2)["answer"], "answer-a")
        self.release["c"].set()
        self.assertEqual(self.server.jobs.wait_for_turn("c")["answer"], "answer-c")
        self.assertEqual(self.submit("a")["answer"], "answer-a")
        self.assertEqual(len(self.server.store.thread("t-a")["turns"]), 1)
        self.assertTrue(self.started.empty())

    def test_retry_runs_once_when_due_even_with_other_workers_blocked(self):
        self.start("server.openrouter_reader:OpenRouterReader")
        self.server.jobs.retry_delays = (1,)
        for name in "abd":
            self.submit(name)
            self.assertEqual(self.started.get(timeout=2), name)
        self.release["d"].set()
        self.assertEqual(self.started.get(timeout=3), "d")
        failed = self.server.jobs.wait_for_turn("d")
        self.assertEqual((failed["status"], failed["retry_count"]), ("error", 1))
        self.assertTrue(self.started.empty())

    def test_other_providers_serialize_and_deleted_work_never_retries(self):
        self.start("custom:Reader")
        self.server.jobs.retry_delays = (0,)
        self.submit("d")
        self.assertEqual(self.started.get(timeout=2), "d")
        self.submit("a")
        with self.assertRaises(Empty):
            self.started.get(timeout=0.15)
        self.server.store.delete("t-d")
        self.release["d"].set()
        self.assertEqual(self.started.get(timeout=2), "a")
        self.release["a"].set()
        self.assertEqual(self.server.jobs.wait_for_turn("a")["answer"], "answer-a")
        with self.assertRaises(APIError) as missing:
            self.server.store.get_turn("d")
        self.assertEqual(missing.exception.status, 404)
        self.assertTrue(self.started.empty())
