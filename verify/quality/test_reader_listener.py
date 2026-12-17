"""Exercise the Funnel target and the management listener over real sockets."""
from contextlib import ExitStack
from http.client import HTTPConnection
import json
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from server.app import service


class ReaderListenerTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(TemporaryDirectory())
        answer = {"answer": "灯塔仍有用。", "followups": ["追问" + str(i) for i in range(8)], "model": "fixture"}
        self.manager = stack.enter_context(service("127.0.0.1", 0, directory, lambda *_: answer,
                                                  public_reader_port=0))
        worker = Thread(target=self.manager.serve_forever)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.manager.shutdown)
        self.reader = self.manager.reader

    def request(self, server, method, path, token=None, body=None, expanded=False):
        conn = HTTPConnection(*server.server_address, timeout=6)
        headers = {"Content-Type": "application/json"}
        if expanded:
            headers["X-DeepRead-Followups"] = "8"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_pair_read_and_revoke(self):
        status, data = self.request(self.manager, "POST", "/api/pairing", self.manager.admin, {"name": "Kindle"})
        self.assertEqual(status, 200)
        code = {"code": data["code"]}
        status, result = self.request(self.reader, "POST", "/api/pair", body=code)
        self.assertEqual(status, 200)
        self.assertEqual(self.request(self.reader, "POST", "/api/pair", body=code)[0], 401)
        token = result["token"]
        for path in ("/api/threads", "/api/changes?since=0"):
            self.assertEqual(self.request(self.reader, "GET", path, token)[0], 200)
        question = {"id": "first", "thread_id": "sample", "question": "展开讲讲", "mode": "explain",
                    "selection": {"book_id": "book", "quote": "两岸合建灯塔。", "anchor": "p1"}}
        self.assertEqual(self.request(self.reader, "POST", "/api/turns", token, question)[0], 202)
        status, thread = self.request(self.manager, "GET", "/api/threads/sample", self.manager.admin)
        self.assertEqual(status, 200)
        self.assertEqual(thread["turns"][0]["id"], "first")
        self.assertEqual(self.request(self.reader, "GET", "/api/turns/first", token)[1]["question"], "展开讲讲")
        status, turn = self.request(self.reader, "GET", "/api/turns/first?wait=4", token, expanded=True)
        self.assertEqual((status, turn["status"], turn["model"], len(turn["followups"])), (200, "done", "fixture", 8))
        old_thread = self.request(self.reader, "GET", "/api/threads/sample", token)[1]
        self.assertEqual(len(old_thread["turns"][0]["followups"]), 3)
        new_thread = self.request(self.reader, "GET", "/api/threads/sample", token, expanded=True)[1]
        self.assertEqual(len(new_thread["turns"][0]["followups"]), 8)
        status, result = self.request(self.manager, "GET", "/api/devices", self.manager.admin)
        self.assertEqual(status, 200)
        device = result["devices"][0]["id"]
        self.assertEqual(self.request(self.manager, "DELETE", "/api/devices/" + device, self.manager.admin)[0], 200)
        self.assertEqual(self.request(self.reader, "GET", "/api/threads", token)[0], 401)

    def test_reader_only(self):
        self.assertEqual(self.reader.server_address[0], "127.0.0.1")
        for method, path in (("GET", "/"), ("GET", "/app.js"), ("GET", "/api/config"),
                             ("PUT", "/api/config"), ("POST", "/api/pairing"), ("GET", "/api/devices"),
                             ("DELETE", "/api/threads/example"), ("GET", "/api/unknown")):
            with self.subTest(path=path, method=method):
                self.assertEqual(self.request(self.reader, method, path, self.manager.admin)[0], 404)
        for method, path in (("GET", "/api/threads"), ("GET", "/api/turns/question"),
                             ("POST", "/api/turns"), ("POST", "/api/turns/question/retry")):
            for token in (None, self.manager.admin):
                self.assertEqual(self.request(self.reader, method, path, token)[0], 401)
