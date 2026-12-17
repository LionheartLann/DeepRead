"""Exercise the configured adapters against an HTTP endpoint on loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

from server.model import (ModelError, RetryableModelError, generate, read_public_config,
                          reading_modes, save_config, worker_count)
from verify.quality.test_openrouter_reader import entry, completion


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get("Authorization"), None))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"data": [entry("fixture:free")]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, self.headers.get("Authorization"), body))
        self.send_response(self.server.status)
        if self.server.status == 307:
            self.send_header("Location", "/unexpected")
        self.end_headers()
        self.wfile.write(json.dumps(self.server.reply).encode())


class AdapterTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DEEPREAD_ANSWER_PROVIDER="", DEEPREAD_API_KEY_FILE="",
                         DEEPREAD_OPENROUTER_KEY_FILE="")
        env.start()
        self.addCleanup(env.stop)
        folder = tempfile.TemporaryDirectory()
        self.data = Path(folder.name)
        self.addCleanup(folder.cleanup)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.calls = []
        self.http.status = 200
        self.http.reply = completion("configured")
        self.url = "http://127.0.0.1:%d" % self.http.server_port
        self.key = secrets.token_hex(20)
        self.settings = {"provider": "openai", "base_url": self.url + "/v1", "model": "configured"}
        self.selection = {"quote": "The light crossed the bay.", "reading_mode": "history",
                          "answer_language": "en", "language": "zh"}
        listener = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        listener.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(listener.join)
        self.addCleanup(self.http.shutdown)

    def ask(self):
        return generate(self.selection, [], "Explain.", "explain", self.data)

    def test_settings_are_private_and_openai_receives_the_language_and_focus(self):
        save_config(self.data, dict(self.settings, api_key=self.key))
        self.assertEqual((self.data / "provider.json").stat().st_mode & 0o777, 0o600)
        public = read_public_config(self.data)
        self.assertNotIn(self.key, json.dumps(public))
        self.assertNotIn("api_key", public)
        self.assertTrue(public["has_key"])
        self.assertFalse(public["locked"])
        self.assertEqual(worker_count(self.data), 3)
        save_config(self.data, dict(self.settings, api_key="", model="deployment"))
        response = self.http.reply["choices"][0]["message"]
        response["content"] = json.dumps({"answer": "A ship could follow the beam."})
        result = self.ask()
        self.assertEqual(result["model"], "configured")
        self.assertEqual(result["answer"], "A ship could follow the beam.")
        self.assertIn("Can you give a concrete example?", result["followups"])
        route, auth, request = self.http.calls[0]
        self.assertEqual(route, "/v1/chat/completions")
        self.assertEqual(auth, "Bearer " + self.key)
        self.assertEqual(request["model"], "deployment")
        self.assertFalse(request["stream"])
        self.assertEqual(request["response_format"]["type"], "json_object")
        prompt = request["messages"][0]["content"]
        self.assertIn("in English", prompt)
        self.assertIn("period", prompt)
        self.assertEqual(json.loads(request["messages"][1]["content"])["quote"], self.selection["quote"])

    def test_changing_service_does_not_reuse_the_key(self):
        save_config(self.data, dict(self.settings, api_key=self.key))
        save_config(self.data, dict(self.settings, base_url=self.url + "/different"))
        self.ask()
        self.assertFalse(read_public_config(self.data)["has_key"])
        self.assertIsNone(self.http.calls[0][1])
        save_config(self.data, dict(self.settings, base_url=self.url, api_key=self.key))
        save_config(self.data, {"provider": "ollama", "model": "local", "base_url": self.url})
        self.assertFalse(read_public_config(self.data)["has_key"])
        self.http.reply = {"model": "local:latest", "done": True,
                           "message": {"content": json.dumps({"answer": "回答"})}}
        self.selection.update(answer_language="zh", reading_mode="science")
        answer = self.ask()
        self.assertEqual(answer["answer"], "回答")
        self.assertEqual(answer["model"], "local:latest")
        self.assertIn("能用一个具体例子讲讲吗？", answer["followups"])
        route, auth, request = self.http.calls[-1]
        self.assertEqual(route, "/api/chat")
        self.assertIsNone(auth)
        self.assertEqual(request["format"]["properties"]["followups"]["minItems"], 8)
        self.assertIn("改变一个条件", request["messages"][0]["content"])
        self.assertFalse(request["stream"])

    def test_openrouter_gui_key_is_scoped_to_the_fixed_api(self):
        save_config(self.data, {"provider": "openrouter", "api_key": self.key,
                                "base_url": "https://ignored.example", "model": "paid"})
        self.assertEqual(read_public_config(self.data)["base_url"], "")
        self.http.reply = completion("fixture:free")
        with patch("server.openrouter_reader.API", self.url):
            self.assertEqual(len(self.ask()["followups"]), 8)
        self.assertEqual(len(self.http.calls), 2)
        self.assertEqual([call[1] for call in self.http.calls], ["Bearer " + self.key] * 2)
        body = self.http.calls[-1][2]
        self.assertEqual(body["model"], "fixture:free")
        self.assertEqual(body["provider"]["max_price"], {"prompt": 0, "completion": 0, "request": 0})

    def test_env_is_pinned_and_never_lends_its_key_to_the_web(self):
        path = self.data / "key"
        path.write_text(self.key + "\n")
        save_config(self.data, self.settings)
        with patch.dict(os.environ, DEEPREAD_ANSWER_PROVIDER="openai", DEEPREAD_API_KEY_FILE=str(path),
                        DEEPREAD_MODEL="configured", DEEPREAD_BASE_URL=self.url):
            self.assertTrue(read_public_config(self.data)["locked"])
            with self.assertRaises(ValueError):
                save_config(self.data, dict(self.settings, base_url="https://other.example/v1"))
            self.ask()
            self.assertEqual(self.http.calls[-1][1], "Bearer " + self.key)
        self.ask()
        self.assertIsNone(self.http.calls[-1][1])

    def test_no_custom_code_or_unsafe_urls_and_no_partial_save(self):
        save_config(self.data, self.settings)
        for value in ("http://example.test", "file:///etc/hosts", "https://127.0.0.1:0",
                      "https://a.example/v1?key=hidden", "https://a.example/#key", "https://a.example:65536",
                      "https://name:password@example.test", "https://169.254.169.254", "https://a.example\nb",
                      "http://127.0.0.1:12@other.example", "https://example.com/{one,two}"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                save_config(self.data, dict(self.settings, base_url=value))
        for body in ({"provider": "some.module:Factory"}, {"provider": "openrouter"},
                     {"provider": "openai", "model": "m"}, {"provider": "ollama"},
                     {"provider": []}, dict(self.settings, api_key="first\nsecond")):
            with self.assertRaises(ValueError):
                save_config(self.data, body)
        self.assertEqual(read_public_config(self.data)["base_url"], self.settings["base_url"])
        self.assertEqual(self.http.calls, [])

    def test_errors_are_sanitized_and_redirects_do_not_forward_highlights(self):
        save_config(self.data, dict(self.settings, api_key=self.key))
        self.http.reply = {"error": self.key, "quote": self.selection["quote"]}
        for code, kind in [(401, ModelError), (307, ModelError), (429, RetryableModelError),
                           (503, RetryableModelError), (200, RetryableModelError)]:
            self.http.status = code
            count = len(self.http.calls)
            with self.subTest(code=code), self.assertRaises(kind) as error:
                self.ask()
            self.assertIs(type(error.exception), kind)
            self.assertNotIn(self.key, str(error.exception))
            self.assertNotIn(self.selection["quote"], str(error.exception))
            self.assertEqual(len(self.http.calls), count + 1)

    def test_bundled_modes_have_both_labels_and_no_prompt_in_the_ui(self):
        labels = {item["id"]: item for item in reading_modes()}
        self.assertTrue({"default", "history", "science", "literature"}.issubset(labels))
        for item in labels.values():
            self.assertEqual(set(item), {"id", "en", "zh"})
            self.assertTrue(item["en"] and item["zh"])
        self.assertEqual(labels["literature"]["en"], "Literature")
