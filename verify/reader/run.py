"""Drive real Lua menu callbacks through an isolated personal HTTP service."""
import argparse
import json
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from server.app import service

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
PLUGIN = PROJECT / "plugin/deepread.koplugin"
BOOK = "合作的条件"
QUOTE = "条约仍在，共同行动的意愿却会改变。"


def verify(lua, archive, fmt="epub", locale="zh", plugin=PLUGIN):
    calls = []

    def answer(selection, history, question, mode, data_dir):
        if selection["quote"] == "Japan":
            assert selection["ui_language"] == "en" and selection["answer_language"] == "zh"
            assert selection["reading_mode"] == "science"
            assert question == "What changed?" and not history
            calls.append((1, mode, question))
            return {"answer": "东岸修建了公路。", "followups": ["哪一条路？", "发生在哪里？"],
                    "model": "reader-contract-fixture", "sources": []}
        assert selection['title'] == BOOK
        assert selection['author'] == '样本作者'
        assert selection['chapter'] == '第一章'
        assert selection['quote'] == QUOTE
        assert selection['context'] == '讨论的是两国合作。'
        assert selection["ui_language"] == selection["answer_language"] == locale
        assert selection["language"] == "zh-CN"
        assert selection["reading_mode"] == "default"
        depth = len(history) + 1
        calls.append((depth, mode, question))
        labels = '甲乙' if depth == 2 else '甲乙丙丁戊己庚辛'
        return {'answer': f'第{depth}轮解释。', 'followups': [f'问题{depth}{label}？' for label in labels],
                'model': 'codex' if depth == 2 else 'reader-contract-fixture', 'sources': []}

    with tempfile.TemporaryDirectory(prefix="reader-verify-") as storage:
        scratch = Path(storage)
        with ZipFile(archive) as release:
            (scratch / "dkjson.lua").write_bytes(release.read("koreader/common/dkjson.lua"))
            source = release.read("koreader/frontend/apps/reader/modules/readerhighlight.lua").decode()
            methods = ["addToHighlightDialog", "onShowHighlightMenu", "highlightFromHoldPos", "onClose"]
            blocks = []
            for method in methods:
                match = re.search(r"^function ReaderHighlight:" + method + r"\(.*?^end$", source, re.M | re.S)
                if match is None:
                    raise ValueError("KOReader release is missing " + method)
                blocks.append(match.group())
            (scratch / "readerhighlight.lua").write_text("\n".join(blocks))
        with service('127.0.0.1', 0, scratch / 'service', answer) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'

            def request(method, path, token, payload):
                data = json.dumps(payload).encode() if payload is not None else None
                headers = {"Content-type": "application/json", "X-DeepRead-Followups": "8"}
                if token:
                    headers['Authorization'] = 'Bearer ' + token
                req = Request(base + path, data, headers, method=method)
                try:
                    with urlopen(req, timeout=5) as reply:
                        return [reply.status, json.load(reply)]
                except HTTPError as exc:
                    return [exc.code, json.load(exc)]

            try:
                _, code = request('POST', '/api/pairing', server.admin, {})
                args = [lua, str(HERE / "reader.lua"), str(plugin.resolve()),
                        str(scratch), base, fmt, locale]
                with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      text=True, encoding='utf-8') as proc:
                    try:
                        proc.stdin.write(json.dumps(code['code']) + '\n')
                        proc.stdin.flush()
                        for line in proc.stdout:
                            message = json.loads(line)
                            result = request(message['method'], message['path'], message.get('token'),
                                             message.get('body'))
                            proc.stdin.write(json.dumps(result, ensure_ascii=False) + '\n')
                            proc.stdin.flush()
                        if proc.wait():
                            raise RuntimeError('Lua UI flow failed')
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                assert [(depth, mode) for depth, mode, _ in calls] == [
                    (1, 'explain'), (2, 'ask'), (3, 'ask'), (4, 'rephrase'), (1, 'ask')], calls
                assert [entry[2] for entry in calls[1:3]] == ['问题1辛？', '问题2乙？'], calls
                _, listing = request('GET', '/api/threads', server.admin, None)
                assert len(listing["threads"]) == 2, listing
                threads = {item["selection"]["quote"]: item["id"] for item in listing["threads"]}
                for quote, count in ((QUOTE, 4), ("Japan", 1)):
                    _, history = request("GET", "/api/threads/" + threads[quote], server.admin, None)
                    assert [t["status"] for t in history["turns"]] == ["done"] * count
                    if quote == "Japan":
                        assert history["turns"][0]["question"] == "What changed?"
                        assert history["selection"]["reading_mode"] == "science"
                print(f"PASS ({fmt}/{locale}): four conversation turns and a custom first question via HTTP.")
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lua', default=shutil.which('lua5.1') or shutil.which('lua') or 'lua')
    parser.add_argument('--archive', type=Path,
                        default=PROJECT.parent / 'koreader-kindlepw2-v2026.07.1.zip')
    parser.add_argument("--plugin", type=Path, default=PLUGIN, help="Extracted deepread.koplugin directory")
    args = parser.parse_args()
    for fmt in ("epub", "pdf"):
        for locale in ("zh", "en"):
            verify(args.lua, args.archive, fmt, locale, args.plugin)
