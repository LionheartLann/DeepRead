#!/usr/bin/env python3
"""Launch and verify a freshly built distribution. Never attach to a running library."""
import argparse
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
PY = [sys.executable, "-B"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(out, name, result):
    (out / name).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(out, name, *args):
    print("RUN", name, flush=True)
    with (out / (name + ".log")).open("w") as log:
        print(*args, file=log, flush=True)
        result = subprocess.run(args, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=480)
        print("exit", result.returncode, file=log)
    result.check_returncode()


def doctor(server, worker, root, data):
    from server import app

    assert worker.is_alive() and server.server_address[0] == "127.0.0.1"
    assert server.reader.server_address[0] == "127.0.0.1"
    assert app.WEB.resolve() == root / "web" and server.data_dir == data.resolve()
    assert server.archive.mode == "local" and server.archive.repo == data.resolve() / "notes"
    checks = {}
    for route in ["/healthz", "/", "/app.js", "/library.js", "/style.css", "/api/config", "/api/threads"]:
        conn = HTTPConnection(*server.server_address, timeout=5)
        try:
            conn.request("GET", route, headers={"Authorization": "Bearer " + server.admin})
            response = conn.getresponse()
            assert response.status == 200, (route, response.status)
            body = response.read()
            if route in app.ASSETS:
                asset = "web/" + app.ASSETS[route][0]
                assert body == (root / asset).read_bytes() == (ROOT / asset).read_bytes(), route
            elif route == "/api/threads":
                assert json.loads(body)["threads"] == []
            elif route == "/api/config":
                assert json.loads(body)["archive"]["mode"] == "local"
            else:
                assert json.loads(body)["ok"]
            checks[route] = response.status
        finally:
            conn.close()
    return {"pid": os.getpid(), "local_port": server.server_port, "reader_port": server.reader.server_port,
            "get": checks, "packaged_app_sha256": sha(root / "server/app.py")}


def browser_check(root, out, channel):
    from playwright.sync_api import sync_playwright
    from server.app import service
    from verify.web.browser import exercise, sample

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel)
        for lang in ("en", "zh"):
            with TemporaryDirectory(prefix="deepread-proof-") as temp:
                data = Path(temp)
                with service("127.0.0.1", 0, data, sample, public_reader_port=0, lan=True) as server:
                    worker = Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        record(out, lang + "-doctor.json", doctor(server, worker, root, data))
                        exercise(browser, server, lang, out)
                    finally:
                        server.shutdown()
                        worker.join()
                assert not worker.is_alive() and not server.archive.thread.is_alive()
                assert all(not job.is_alive() for job in server.jobs.threads)
                records = sorted((data / "notes").rglob("*.md"))
                assert len(records) == 2 and len({p.name for p in records}) == 2
                assert sum(p.read_text().count("<!-- deepread:turn ") for p in records) == 5
                assert all(p.read_text().count("<!-- deepread:thread ") == 1 for p in records)
                db = sqlite3.connect((data / "chats.sqlite3").as_uri() + "?mode=ro", uri=True)
                try:
                    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    assert db.execute("SELECT count(*) FROM turns WHERE status='done'").fetchone()[0] == 5
                finally:
                    db.close()
                digest = {p.name: sha(p) for p in records}
            assert not data.exists()
            record(out, lang + "-result.json", {"turns": 5, "notes": digest, "cleaned": True})
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--channel", choices=("chrome","chromium"), default="chrome")
    parser.add_argument("--reader", type=Path, help="Official v2026.07.1 Kindle PW2 ZIP")
    parser.add_argument("--lua", default="luajit")
    parser.add_argument("--emulator", type=Path)
    parser.add_argument("--docker", action="store_true")
    args = parser.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("Assertions must be enabled")
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith("DEEPREAD_") or name in ("PYTHONPATH", "PYTHONHOME"):
            del os.environ[name]
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    print("Evidence", out, flush=True)
    for suite in ("quality","store"):
        run(out, suite, *PY, "-m", "unittest", "discover", "-v", "-s", "verify/" + suite)
    packages = out / "packages"
    run(out, "build", *PY, "tools/package.py", packages)
    for line in (packages / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split("  ", 1)
        assert expected == sha(packages / name), name
    server_zip = packages / "DeepRead-Server.zip"
    verified = ["quality", "store", "package", "browser", "demo"]
    with TemporaryDirectory(prefix="deepread-distribution-") as tmp:
        scratch = Path(tmp).resolve()
        for filename in (server_zip, packages / "deepread.koplugin.zip", packages / "DeepRead-Extension.zip"):
            with ZipFile(filename) as bundle:
                assert bundle.testzip() is None
                assert all(not Path(path).is_absolute() and ".." not in Path(path).parts for path in bundle.namelist())
                bundle.extractall(scratch)
        root = scratch / "DeepRead"
        for path in root.rglob("*"):
            if path.is_file():
                assert sha(path) == sha(ROOT / path.relative_to(root)), path.name
        sys.path[:0] = [str(root), str(ROOT)]
        browser_check(root, out, args.channel)
        run(out, "demo", *PY, "-m", "verify.web.demo", "--out", out/"demo", "--channel", args.channel)
        plugin = scratch / "deepread.koplugin"
        if args.reader:
            assert sha(args.reader) == "ea1f575c54492a2c679d128b7f3210fd7d6a87e5f5a1ff1f7a7fe2080ff68f86"
            run(out, "reader", *PY, "-m", "verify.reader.run", "--lua", args.lua, "--archive",
                args.reader.resolve(), "--plugin", plugin)
            verified.append("reader")
        if args.emulator:
            for lang, name in (("en","Two-Shores.epub"), ("zh","Two-Shores-ZH.epub")):
                run(out, "sdl-" + lang, *PY, "-m", "verify.reader.emulator", args.emulator.resolve(), packages/name,
                    "fixture", out/("sdl-" + lang), "--language", lang, "--plugin", plugin)
                folder = out/("sdl-" + lang)
                assert sha(folder/"reading.png") == sha(folder/"back-to-book.png")
            verified.append("emulator")
    assert not scratch.exists()
    if args.docker:
        run(out, "compose", *PY, "-m", "verify.docker", "--server", server_zip, "--out", out/"docker")
        verified.append("docker")
    skipped = sorted({"reader", "emulator", "docker"} - set(verified))
    record(out, "result.json", {"passed": verified, "not_run": skipped, "external_model": "fixture",
                               "physical_device": "not_run", "published_release": "not_run"})
    print("PASS", *verified, "| Optional checks not run:", skipped)


if __name__ == "__main__":
    main()
