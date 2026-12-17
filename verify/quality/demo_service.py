"""Run a loopback-only reader UI fixture with temporary data and fixed answers."""
from pathlib import Path
from tempfile import TemporaryDirectory

from server.app import service


def fixture(selection, history, question, mode, data_dir):
    turns = [
        ("条约写下的是双方的约定。如果一方的船已改走陆路，它从灯塔得到的好处会变少。即使约定仍在，它也可能希望少出一份维护费。",
         ["两岸为什么还愿意合作？", "船改走陆路，谁来付维护费？"]),
        ("仍靠海运的一方希望灯塔继续亮着。另一方也可能需要备用航路。共同利益还在，只是双方看重它的程度不同。",
         ["如果只有一边还在使用呢？", "怎样重新协商出资？"]),
        ("假设灯塔每年要花十万元。西岸愿出八万，东岸为保留备用航路愿出两万，那两边仍然有机会一起维护它。",
         ["换成共同防务会怎样？", "承诺能否降低协商成本？"])
    ]
    answer, options = turns[min(len(history), len(turns)-1)]
    return {"answer": answer, "followups": options, "model": "界面测试样例", "sources": []}


if __name__ == "__main__":
    with TemporaryDirectory() as directory, service("127.0.0.1", 0, directory, fixture) as srv:
        print("URL", f"http://127.0.0.1:{srv.server_port}", flush=True)
        print("配对码", srv.store.pairing_code("KOReader 模拟器")["code"], flush=True)
        print("临时管理员凭证位置", Path(directory) / "admin.token", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
