"""Exercise concurrent routing, response deadlines and safe fallback."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from server.model import generate, load_provider
from server.openrouter_reader import OpenRouterReader, PRICE_CAP
from verify.quality.test_openrouter_reader import entry, completion


class OpenRouterBurst(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "key"
        path.write_text("fixture-key")
        env = patch.dict(os.environ, DEEPREAD_OPENROUTER_KEY_FILE=str(path))
        env.start()
        self.addCleanup(env.stop)

    def test_concurrent_questions_use_distinct_free_candidates_and_one_catalog(self):
        load_provider.cache_clear()
        self.addCleanup(load_provider.cache_clear)
        catalog = []
        models = ["a:free", "b:free", "c:free"]
        barrier = threading.Barrier(3, timeout=3)
        start = threading.Barrier(3, timeout=3)

        def cold_provider():
            time.sleep(0.05)
            return OpenRouterReader()

        def ask(n):
            start.wait()
            return generate({"quote": str(n)}, [], str(n), "explain", None)

        def request(route, key, body=None):
            if body is None:
                catalog.append(route)
                time.sleep(0.08)
                return {"data": [entry("paid", "1")] + [entry(m) for m in models]}
            self.assertEqual(body["provider"]["max_price"], PRICE_CAP)
            barrier.wait()
            return completion(body["model"])

        with patch.dict(os.environ, DEEPREAD_ANSWER_PROVIDER="server.openrouter_reader:OpenRouterReader"), \
                patch.object(OpenRouterReader, "request", side_effect=request), \
                patch("server.openrouter_reader.OpenRouterReader", side_effect=cold_provider), \
                ThreadPoolExecutor(3) as pool:
            answers = list(pool.map(ask, range(3)))
        self.assertCountEqual([a["model"] for a in answers], models)
        self.assertEqual(len(catalog), 1)

    def test_deadline_interrupts_keepalive_bytes_and_switches_model(self):
        calls = []
        interrupted = threading.Event()
        stop = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"data": [entry("slow:free"), entry("ok:free")]}).encode())

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((body["model"], self.headers.get("Authorization"),
                              json.loads(body["messages"][1]["content"])))
                self.send_response(200)
                self.end_headers()
                if body["model"] == "slow:free":
                    for _ in range(60):
                        if stop.wait(0.03):
                            return
                        try:
                            self.wfile.write(b" ")
                        except OSError:
                            interrupted.set()
                            return
                self.wfile.write(json.dumps(completion(body["model"])).encode())

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
            listener = threading.Thread(target=httpd.serve_forever, daemon=True)
            listener.start()
            payload = {"question": '为何 "下雨"？\n第二行\\', "quote": "雨" * 40000}
            try:
                with patch("server.openrouter_reader.API", "http://127.0.0.1:%d" % httpd.server_port), \
                        patch("server.openrouter_reader.ANSWER_TIMEOUT", 0.35):
                    reader = OpenRouterReader()
                    first = reader.answer("instructions", payload)
                    self.assertTrue(interrupted.wait(1))
                    second = reader.answer("instructions", payload)
            finally:
                stop.set()
                httpd.shutdown()
                listener.join()
        self.assertEqual([first["model"], second["model"]], ["ok:free", "ok:free"])
        self.assertEqual([row[0] for row in calls], ["slow:free", "ok:free", "ok:free"])
        self.assertTrue(all(key == "Bearer fixture-key" and sent == payload for _, key, sent in calls))

    def test_invalid_json_from_one_model_does_not_delay_next_candidate(self):
        reader = OpenRouterReader()
        replies = [(200, json.dumps({"data": [entry("bad:free"), entry("good:free")]}).encode()),
                   (200, b"invalid"), (200, json.dumps(completion("good:free")).encode())]
        with patch("server.openrouter_reader._http", side_effect=replies):
            self.assertEqual(reader.answer("instructions", {})["model"], "good:free")
