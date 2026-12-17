"""Exercise bootstrap, settings and LAN authority through public HTTP routes."""
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from server.app import login_link, service


class SetupTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, DEEPREAD_ANSWER_PROVIDER="", DEEPREAD_NOTES_DIR=""))
        self.gate = threading.Event()
        self.running = threading.Event()

        def generate(selection, history, question, mode, directory):
            self.running.set()
            if not self.gate.wait(4):
                raise RuntimeError
            return {"answer": "Light", "followups": [], "model": "fixture"}

        root = stack.enter_context(TemporaryDirectory())
        self.server = stack.enter_context(service("127.0.0.1", 0, root, generate, public_reader_port=0, lan=True))
        worker = threading.Thread(target=self.server.serve_forever)
        worker.start()
        stack.callback(worker.join)
        stack.callback(self.server.shutdown)
        stack.callback(self.gate.set)

    def request(self, path, token="", body=None, method=None, lan=False):
        target = self.server.reader if lan else self.server
        conn = HTTPConnection("127.0.0.1", target.server_port, timeout=5)
        try:
            conn.request(method or ("POST" if body is not None else "GET"), path,
                         json.dumps(body) if body is not None else None,
                         {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_single_use_local_login_and_lan_role(self):
        data = {"ticket": login_link(self.server).split("#start/")[1]}
        self.assertEqual(self.request("/api/start", body=data, lan=True)[0], 404)
        self.assertEqual(self.request("/api/start", body=data), (200, {"token": self.server.admin}))
        self.assertEqual(self.request("/api/start", body=data)[0], 401)
        old = {"ticket": login_link(self.server).split("#start/")[1]}
        login_link(self.server)
        self.assertEqual(self.request("/api/start", body=old)[0], 401)
        self.assertEqual(self.request("/api/config")[0], 401)
        code = self.request("/api/pairing", self.server.admin, {})[1]["code"]
        device = self.request("/api/pair", body={"code": code}, lan=True)[1]["token"]
        for path in ("/api/config", "/api/devices", "/api/pairing", "/api/diagnose"):
            self.assertEqual(self.request(path, device, lan=True)[0], 404)
            self.assertEqual(self.request(path, device)[0], 403)
        self.assertEqual(self.request("/api/threads", self.server.admin, lan=True)[0], 401)
        self.assertEqual(self.request("/api/modes", device, lan=True)[0], 200)
        self.gate.set()
        self.assertEqual(self.request("/api/diagnose", self.server.admin, {})[0], 200)
        self.assertEqual(self.request("/api/threads", device, lan=True)[1]["threads"], [])

    def test_no_provider_change_mid_question(self):
        selection = dict(book_id="b",anchor="p",quote="A lighthouse",ui_language="en",answer_language="en")
        body = dict(id="q",thread_id="t",mode="ask",question="Where?",selection=selection)
        user = self.server.admin
        for key in ("ui_language", "answer_language", "reading_mode"):
            invalid = dict(body, selection=dict(selection, **{key: ["bad"]}))
            self.assertEqual(self.request("/api/turns", user, invalid)[0], 400)
        self.assertEqual(self.request("/api/turns", user, body)[0], 202)
        self.assertTrue(self.running.wait(2))
        model = {"provider": "ollama", "model": "local"}
        self.assertEqual(self.request("/api/config", user, model, "PUT")[0], 409)
        self.gate.set()
        self.assertEqual(self.request("/api/turns/q?wait=4", user)[1]["status"], "done")
        self.assertEqual(self.request("/api/config", user, model, "PUT")[0], 200)
        self.assertEqual(self.request("/api/config", user)[1]["provider"], "ollama")
