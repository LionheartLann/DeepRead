"""Exercise the configured provider through the HTTP path with a synthetic excerpt."""
import argparse
import json
import tempfile
import threading
import time
from urllib.request import Request, urlopen

from server.app import service
from server.model import generate


SAMPLES = {
    "history": {"title": "冷战之后的同盟", "chapter": "共同防务",
                "quote": "苏联已经解体，当年为应对苏联而成立的北约却继续存在。",
                "context": "两位读者正在讨论共同威胁消失以后，成员国各自还有什么需要。"},
    "engineering": {"title": "建筑里的热泵", "chapter": "冬天的供暖",
                    "quote": "给屋里供暖时，热泵有时要短暂反转，给室外机除霜。",
                    "context": "同一台设备在湿冷天气与干冷天气的表现不同。"},
}


def run(sample):
    with tempfile.TemporaryDirectory() as data, service("127.0.0.1", 0, data, generate) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:" + str(server.server_port)

        def request(path, body=None):
            req = Request(base + path, json.dumps(body).encode() if body is not None else None,
                          headers={"Authorization": "Bearer " + server.admin, "Content-Type": "application/json",
                                   "X-DeepRead-Followups": "8"})
            with urlopen(req, timeout=10) as response:
                return json.load(response)

        try:
            selection = dict(SAMPLES[sample], author="自拟样本", book_id="sample", anchor="p1")
            question = "展开讲讲。"
            parent = None
            for index, mode in enumerate(("explain", "ask", "rephrase"), 1):
                turn = request("/api/turns", {"id": f"q{index}", "thread_id": "sample-dialog",
                               "selection": selection, "question": question, "parent_id": parent, "mode": mode})
                deadline = time.monotonic() + 240
                while turn["status"] in ("running", "pending") and time.monotonic() < deadline:
                    time.sleep(0.5)
                    turn = request("/api/turns/" + turn["id"])
                if turn["status"] != "done":
                    raise RuntimeError(turn["error"] or turn["status"])
                assert turn["answer"] and len(set(turn["followups"])) == 8
                print(json.dumps({key: turn[key] for key in ("id", "parent_id", "question", "model", "answer", "followups")},
                                 ensure_ascii=False), flush=True)
                parent = turn["id"]
                question = turn["followups"][0] if index == 1 else "换个讲法，用具体情境解释上一个问题。"
            assert len(request("/api/threads/sample-dialog")["turns"]) == 3
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", choices=SAMPLES, default="history")
    run(parser.parse_args().sample)
