#!/usr/bin/env python3
"""Exercise a trusted DeepRead-Server.zip from this checkout with local Docker Compose."""
import argparse
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.package import ROOT, SERVER


OLLAMA = """
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
class Model(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/api/chat" or body["model"] != "sample" or body["stream"] is not False:
            return self.send_error(400)
        result = dict(answer="Ships need a light.", followups=["Which town " + str(i) + "?" for i in range(8)])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"done":True, "message":{"content":json.dumps(result)}, "model":"sample"}).encode())
HTTPServer(("127.0.0.1",11434),Model).serve_forever()
"""

NOTE = """
from pathlib import Path
import hashlib, time
for _ in range(60):
    notes = list(Path("/data/notes").rglob("*.md"))
    if len(notes) == 1:
        data = notes[0].read_bytes()
        if data.count(b"Ships need a light.") == 2 and b"What fuel?" in data:
            print(hashlib.sha256(data).hexdigest())
            break
    time.sleep(.2)
else:
    raise RuntimeError("Expected two answers in one Markdown file")
"""


def request(port, path, token="", method="GET", body=None, status=200):
    conn = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path, json.dumps(body) if body is not None else None,
                     {"Content-Type": "application/json", "X-DeepRead-Followups": "8",
                      "Authorization": "Bearer " + token})
        response = conn.getresponse()
        if response.status != status:
            raise RuntimeError(f"{method} {path} returned HTTP {response.status}, expected {status}")
        return json.load(response)
    finally:
        conn.close()


def exercise(root, proof):
    project = proof["project"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DEEPREAD_", "COMPOSE_"))}
    env.update(DEEPREAD_ADMIN_PORT="0", DEEPREAD_READER_PORT="0", DEEPREAD_READER_BIND="127.0.0.1")

    endpoint = env.get("DOCKER_HOST") or subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], env=env, text=True)
    if not endpoint.startswith(("unix://", "npipe://")):
        raise RuntimeError("Choose a local Docker context to verify local loopback ports")

    def compose(*args):
        return subprocess.check_output(["docker", "compose", "-f", "compose.yaml", "-p", project, *args],
                                       cwd=root, env=env, timeout=300, text=True).strip()

    def execute(*args):
        return compose("exec", "-T", "deepread", *args)

    def ports():
        result = []
        for port in ("8765", "8766"):
            host, number = compose("port", "deepread", port).rsplit(":", 1)
            if host != "127.0.0.1":
                raise RuntimeError("Expected an isolated loopback port")
            result.append(int(number))
        if request(result[0], "/healthz") != {"ok": True}:
            raise RuntimeError("Unhealthy server")
        return result

    try:
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "90")
        manager, reader = ports()
        proof["uid"] = int(execute("id", "-u"))
        if not proof["uid"]:
            raise RuntimeError("Server is running as root")
        admin = execute("cat", "/data/admin.token")
        request(manager, "/api/config", status=401)
        request(reader, "/api/threads", admin, status=401)
        for path in ("/api/config", "/api/devices", "/api/pairing"):
            request(reader, path, admin, status=404)
        proof["admin_isolated"] = True
        compose("exec", "-d", "deepread", "python", "-c", OLLAMA)
        execute("curl", "-fs", "--retry", "5", "--retry-connrefused", "http://127.0.0.1:11434/")
        request(manager, "/api/config", admin, "PUT", {"provider": "ollama", "model": "sample"})
        result = request(manager, "/api/diagnose", admin, "POST", {})
        if result["model"] != "sample" or request(manager, "/api/threads", admin)["threads"]:
            raise RuntimeError("Diagnostic failed or saved a conversation")
        pairing = request(manager, "/api/pairing", admin, "POST", {"name": "Phone"})
        phone = request(reader, "/api/pair", "", "POST", {"code": pairing["code"]})["token"]
        request(manager, "/api/config", phone, status=403)
        selection = dict(book_id="light", title="Two Shores", quote="Ships use the lighthouse.",
                         anchor="1", answer_language="en", reading_mode="science")
        for turn in [dict(id="first", mode="explain", question="Explain", selection=selection),
                     dict(id="next", mode="ask", question="What fuel?", parent_id="first")]:
            request(reader, "/api/turns", phone, "POST", dict(thread_id="fixture", **turn), status=202)
            answer = request(reader, "/api/turns/" + turn["id"] + "?wait=4", phone)
            if answer["status"] != "done" or len(set(answer["followups"])) != 8:
                raise RuntimeError("Expected a completed answer and eight follow-ups")
        proof["note_sha256"] = execute("python", "-c", NOTE)
        compose("restart", "deepread")
        compose("up", "-d", "--wait", "--no-recreate", "--wait-timeout", "90")
        manager, reader = ports()
        config = request(manager, "/api/config", admin)
        turns = request(reader, "/api/threads/fixture", phone)["turns"]
        if (config["provider"] != "ollama" or [t["id"] for t in turns] != ["first", "next"]
                or turns[1]["parent_id"] != "first" or proof["note_sha256"] != execute("python", "-c", NOTE)):
            raise RuntimeError("Restart changed provider, conversation or Markdown")
        proof.update(restart=True, turns=len(turns), model="Ollama HTTP fixture", notes=1)
    finally:
        compose("down", "--volumes", "--rmi", "local")
        proof["cleaned"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    proof = dict(project="deepread-verify-" + secrets.token_hex(8), result="FAIL", cleaned=False,
                 server_sha256=sha256(args.server.read_bytes()).hexdigest())
    try:
        with TemporaryDirectory() as folder, ZipFile(args.server) as archive:
            if sorted(archive.namelist()) != sorted("DeepRead/" + item for item in SERVER):
                raise ValueError("Unexpected server package contents")
            for name in SERVER:
                if archive.read("DeepRead/" + name) != (ROOT / name).read_bytes():
                    raise ValueError(f"{name} differs from this checkout")
            archive.extractall(folder)
            exercise(Path(folder) / "DeepRead", proof)
        proof["result"] = "PASS"
    finally:
        (args.out / "docker.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print("PASS Docker Compose, pairing, Ollama HTTP fixture, two turns, Markdown and restart")


if __name__ == "__main__":
    main()
