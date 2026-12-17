"""Replay the test EPUB on an official macOS KOReader SDL runtime with a clean profile."""
import argparse
from contextlib import contextmanager
from getpass import getpass
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def connection(url):
    if url != "fixture":
        yield url, os.environ.get("DEEPREAD_PAIR") or getpass("One-time pairing code: ")
        return
    from server.app import service
    from .sample_answers import answer
    with tempfile.TemporaryDirectory() as data, service("127.0.0.1", 0, data, answer) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", server.store.pairing_code("KOReader SDL")["code"]
        finally:
            server.shutdown()
            worker.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="Path to extracted official KOReader.app")
    parser.add_argument("epub", type=Path, help="Original sample EPUB matching the selected language")
    parser.add_argument("url", help="Reading service URL or fixture for temporary offline replies")
    parser.add_argument("shots", type=Path, help="New output directory for PNGs")
    parser.add_argument("--language", choices=("en", "zh"), default="zh")
    parser.add_argument("--plugin", type=Path, default=ROOT / "plugin/deepread.koplugin",
                        help="Extracted deepread.koplugin directory")
    args = parser.parse_args()
    runtime = args.app.resolve() / "Contents/koreader"
    shots = args.shots.resolve()
    shots.mkdir(parents=True)
    timeout = 60 if args.url == "fixture" else 720
    with connection(args.url) as (url, code), tempfile.TemporaryDirectory(prefix="deepread-koreader-") as temp:
        home = Path(temp) / "home"
        patches = home / "patches"
        patches.mkdir(parents=True)
        (home / "settings.reader.lua").write_text(
            'return {language="%s", color_rendering=false, last_migration_date=99991231}'
            % ("zh_CN" if args.language == "zh" else "en"))
        shutil.copyfile(Path(__file__).with_name("emulator.lua"), patches / "2-reading-flow.lua")
        shutil.copytree(args.plugin, home / "plugins" / "deepread.koplugin")
        book = Path(temp) / "test.epub"
        shutil.copyfile(args.epub, book)
        env = dict(os.environ, KO_HOME=str(home), SDL_VIDEO_DRIVER="dummy", SDL_RENDER_DRIVER="software",
                   DEEPREAD_LANGUAGE=args.language, DEEPREAD_TIMEOUT=str(timeout),
                   DEEPREAD_PAIR=code, DEEPREAD_URL=url, DEEPREAD_SHOTS=str(shots))
        result = subprocess.run([runtime / "luajit", "reader.lua", str(book)], cwd=runtime, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout + 25)
    if result.returncode or "DEEPREAD_FLOW_OK" not in result.stdout:
        raise SystemExit("KOReader flow failed.\n" + result.stdout[-3500:].replace(code, "<pairing code>"))
    if (shots / "reading.png").read_bytes() != (shots / "back-to-book.png").read_bytes():
        print("Return position matched; framebuffer contents differed.")
    print("\n".join(line for line in result.stdout.splitlines()
                    if line.startswith(("Selected", "Pressed", "DEEPREAD_FLOW_OK"))))


if __name__ == "__main__":
    main()
