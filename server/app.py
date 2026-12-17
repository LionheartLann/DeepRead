"""Start the personal reading service with python3 -m server.app."""

import argparse
import contextlib
import fcntl
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import model
from .model import ModelError, RetryableModelError
from .store import APIError, Store, identifier, text
from .archive import configured_worker


WEB = Path(__file__).resolve().parent.parent / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/app.js": ("app.js", "application/javascript"),
    "/library.js": ("library.js", "application/javascript"),
    "/style.css": ("style.css", "text/css"),
}
DEFAULT_DATA = Path.home() / ".local" / "share" / "koreader-deepread"


class Jobs:
    retry_delays = (15, 60, 180)

    def __init__(self, store, data_dir, generate, *, workers=1):
        if workers < 1:
            raise ValueError("至少需要一个问答工作线程。")
        self.store = store
        self.data_dir = data_dir
        self.generate = generate
        self.available = threading.Condition()
        self.finished = threading.Condition()
        self.stopping = False
        self.threads = [threading.Thread(target=self.run, name=f"deepread-model-{i}", daemon=True)
                        for i in range(workers)]

    def start(self):
        for thread in self.threads:
            thread.start()

    def wake(self):
        with self.available:
            self.available.notify_all()

    def run(self):
        while True:
            with self.available:
                if self.stopping:
                    return
                job = self.store.claim()
                if job is None:
                    self.available.wait(self.store.next_job_wait())
                    continue
            turn, selection, history = job
            try:
                result = self.generate(selection, history, turn["question"], turn["mode"], self.data_dir)
                if not isinstance(result.get("answer"), str) or not result["answer"].strip():
                    raise ValueError("模型未返回正文，可检查设置后重试。")
                self.store.finish(turn["id"], result=result)
            except RetryableModelError as exc:
                retries = turn["retry_count"]
                if retries < len(self.retry_delays):
                    self.store.defer(turn["id"], self.retry_delays[retries])
                    self.wake()
                else:
                    prefix = ("Failed after %d retries. " if selection.get("answer_language") == "en"
                              else "自动重试 %d 次后仍未成功。")
                    self.store.finish(turn["id"], error=prefix % retries + str(exc)[:350])
            except Exception as exc:
                # Only explicit provider/configuration errors may be displayed to readers.
                message = (str(exc) if isinstance(exc, (ValueError, ModelError))
                           else "处理提问时遇到错误，请检查服务与模型配置后重试。")
                self.store.finish(turn["id"], error=message[:400])
            with self.finished:
                self.finished.notify_all()

    def wait_for_turn(self, turn_id):
        def completed():
            turn = self.store.get_turn(turn_id)
            return turn if turn["status"] not in ("pending", "running") else None

        with self.finished:
            return self.finished.wait_for(completed, timeout=4) or self.store.get_turn(turn_id)

    def close(self):
        with self.available:
            self.stopping = True
            self.available.notify_all()
        for thread in self.threads:
            thread.join()


class Handler(BaseHTTPRequestHandler):
    server_version = "DeepRead"
    protocol_version = "HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        # Requests may contain book or device identifiers.
        pass

    def send_bytes(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, status, data):
        # Earlier readers draw every suggestion as a fixed row below the text.
        if self.headers.get("X-DeepRead-Followups") != "8":
            for turn in data.get("turns", [data]):
                if "followups" in turn:
                    turn["followups"] = turn["followups"][:3]
        self.send_bytes(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def body(self):
        size = self.headers.get("Content-Length", "0")
        if not size.isdigit() or len(size) > 8 or int(size) > 524288:
            raise APIError(413, "请求过大。")
        if int(size) == 0:
            return {}
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "请发送 JSON 格式的请求。")
        try:
            body = json.loads(self.rfile.read(int(size)).decode("utf-8"))
        except (ValueError, RecursionError):
            raise APIError(400, "请求不是有效的 JSON。") from None
        if not isinstance(body, dict):
            raise APIError(400, "请求必须是 JSON 对象。")
        return body

    def check_token(self, admin_only=False):
        header = self.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token or len(token) > 256 or not token.isascii():
            raise APIError(401, "请登录或重新配对。")
        if self.server.admin is not None and hmac.compare_digest(token, self.server.admin):
            return
        if self.server.store.authorized(token):
            if admin_only:
                raise APIError(403, "此操作需要管理凭证。")
            return
        raise APIError(401, "凭证无效，请重新登录或配对。")

    def dispatch(self):
        path = urlsplit(self.path)
        method = self.command
        if method == "GET" and path.path in ASSETS:
            filename, mime = ASSETS[path.path]
            data = (WEB / filename).read_bytes()
            if filename == "index.html" and self.server.admin is None:
                data = data.replace(b"<body>", b"<body data-reader>")
            self.send_bytes(200, data, mime)
            return
        if path.path == "/healthz" and method == "GET":
            return self.json_reply(200, {"ok": True})
        if path.path == "/api/start" and method == "POST":
            ticket = text(self.body().get("ticket"), "ticket", 128, required=True)
            with self.server.ticket_lock:
                if (self.client_address[0] != "127.0.0.1" or not ticket.isascii()
                        or time.monotonic() >= self.server.ticket_expiry
                        or not hmac.compare_digest(ticket, self.server.ticket)):
                    raise APIError(401, "Login link expired / 登录链接已过期")
                self.server.ticket_expiry = 0
            return self.json_reply(200, {"token": self.server.admin})
        if path.path == "/api/pair" and method == "POST":
            code = text(self.body().get("code", ""), "code", 32, required=True)
            self.json_reply(200, self.server.store.pair(code.strip()))
            return
        parts = path.path.strip("/").split("/")
        if len(parts) < 2 or parts[0] != "api":
            raise APIError(404, "未找到页面。")
        resource = parts[1]
        self.check_token(admin_only=resource in {"config", "devices", "pairing", "diagnose"})
        store = self.server.store
        if len(parts) == 2:
            if resource == "modes" and method == "GET":
                return self.json_reply(200, {"modes": model.reading_modes()})
            if resource == "diagnose" and method == "POST":
                if not self.server.testing.acquire(blocking=False):
                    raise APIError(409, "Test already running / 正在测试")
                try:
                    sample = {"title": "Two shores", "quote": "Two ports share a lighthouse.", "answer_language": "en"}
                    result = self.server.jobs.generate(sample, [], "Why share the cost?", "ask", self.server.data_dir)
                    if not result.get("answer"):
                        raise APIError(502, "Empty response / 模型未返回正文")
                    return self.json_reply(200, {"model": result.get("model", "")})
                except ModelError as exc:
                    raise APIError(502, str(exc)[:400]) from None
                finally:
                    self.server.testing.release()
            if resource == "turns" and method == "POST":
                result = store.submit(self.body())
                self.server.jobs.wake()
                self.json_reply(202 if result["status"] in ("pending", "running") else 200, result)
                return
            if resource == "threads" and method == "GET":
                return self.json_reply(200, store.listing())
            if resource == "devices" and method == "GET":
                return self.json_reply(200, store.devices())
            if resource == "pairing" and method == "POST":
                return self.json_reply(200, store.pairing_code(self.body().get("name", "")))
            if resource == "changes" and method == "GET":
                since = parse_qs(path.query).get("since", ["0"])[0]
                if not since.isascii() or not since.isdecimal() or len(since) > 18:
                    raise APIError(400, "同步游标无效。")
                return self.json_reply(200, store.changes(int(since)))
            if resource == "config" and method in ("GET", "PUT"):
                from .model import read_public_config, save_config
                if method == "PUT":
                    if self.client_address[0] != "127.0.0.1" and not self.server.container:
                        raise APIError(403, "Change providers from localhost / 请在服务主机上修改模型")
                    try:
                        body = self.body()
                        with store.db(write=True) as db:
                            if db.execute("SELECT 1 FROM turns WHERE status IN ('pending','running') LIMIT 1").fetchone():
                                raise APIError(409, "Finish queued questions first / 请等待队列处理完成")
                            save_config(self.server.data_dir, body)
                    except ValueError as exc:
                        raise APIError(400, str(exc)[:400]) from None
                config = read_public_config(self.server.data_dir)
                config["reader_urls"] = self.server.reader_urls
                config["locked"] |= self.client_address[0] != "127.0.0.1" and not self.server.container
                archive = self.server.archive
                config["archive"] = (dict(archive.state, directory=str(archive.repo)) if archive else None)
                return self.json_reply(200, config)
        if len(parts) == 3:
            record_id = identifier(parts[2])
            if resource == "turns" and method == "GET":
                if parse_qs(path.query).get("wait") == ["4"]:
                    return self.json_reply(200, self.server.jobs.wait_for_turn(record_id))
                return self.json_reply(200, store.get_turn(record_id))
            if resource == "threads" and method == "GET":
                return self.json_reply(200, store.thread(record_id))
            if resource == "threads" and method == "DELETE":
                return self.json_reply(200, store.delete(record_id))
            if resource == "devices" and method == "DELETE":
                return self.json_reply(200, store.revoke(record_id))
        if len(parts) == 4 and resource == "threads" and parts[3] == "trail" and method == "GET":
            from . import trails
            thread = store.thread(identifier(parts[2]))
            return self.json_reply(200, {"markdown": trails.markdown(thread), "canvas": trails.canvas(thread)})
        if len(parts) == 4 and resource == "turns" and parts[3] == "retry" and method == "POST":
            result = store.retry(identifier(parts[2]))
            self.server.jobs.wake()
            return self.json_reply(202, result)
        raise APIError(404, "未找到接口。")

    def handle_method(self):
        try:
            self.dispatch()
        except APIError as exc:
            self.json_reply(exc.status, {"error": str(exc)})
        except (TimeoutError, BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            print(f"请求处理错误：{type(exc).__name__}", file=sys.stderr)
            self.json_reply(500, {"error": "服务暂时无法完成请求。"})

    do_GET = do_PUT = do_POST = do_DELETE = handle_method


class ReaderHandler(Handler):
    routes = {
        "GET": re.compile(r"/api/(?:changes|threads|(?:turns|threads)/[A-Za-z0-9._:-]{1,180})"),
        "POST": re.compile(r"/api/(?:pair|turns|turns/[A-Za-z0-9._:-]{1,180}/retry)"),
    }

    def dispatch(self):
        route = self.routes.get(self.command)
        target = self.requestline.split()[1].partition("?")[0]
        if route is None or not route.fullmatch(target):
            raise APIError(404, "未找到接口。")
        super().dispatch()


class LanHandler(ReaderHandler):
    routes = dict(ReaderHandler.routes, GET=re.compile(
        r"/api/(?:modes|changes|threads|turns/[A-Za-z0-9._:-]{1,180}|threads/[A-Za-z0-9._:-]{1,180}(?:/trail)?)"))

    def dispatch(self):
        if self.command == "GET" and urlsplit(self.path).path in ASSETS:
            return Handler.dispatch(self)
        super().dispatch()


@contextlib.contextmanager
def reader_listener(port, manager, lan=False):
    if port is None:
        yield None
        return
    host = "0.0.0.0" if lan and port else "127.0.0.1"
    with ThreadingHTTPServer((host, port), LanHandler if lan else ReaderHandler) as reader:
        reader.admin = None
        reader.store = manager.store
        reader.jobs = manager.jobs
        thread = threading.Thread(target=reader.serve_forever, name="deepread-reader", daemon=True)
        thread.start()
        try:
            yield reader
        finally:
            reader.shutdown()
            thread.join()


def load_admin(data_dir):
    token_path = data_dir / "admin.token"
    try:
        fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        token = token_path.read_text().strip()
        if len(token) < 32 or not token.isascii():
            raise RuntimeError("管理凭证文件损坏。请检查 admin.token。")
        return token
    token = secrets.token_urlsafe(32)
    with os.fdopen(fd, "w") as output:
        output.write(token + "\n")
    return token


@contextlib.contextmanager
def service(host, port, data_dir, generate, tls=None, public_reader_port=None, *, workers=None,
            lan=False, container=False):
    data_dir = Path(data_dir).expanduser().resolve()
    if workers is None:
        workers = model.worker_count(data_dir)
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (data_dir / "server.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("这个数据目录已有一个深读服务在运行。") from None
        with ThreadingHTTPServer((host, port), Handler) as server:
            if tls:
                server.socket = tls.wrap_socket(server.socket, server_side=True)
            server.data_dir = data_dir
            server.container = container
            server.ticket_lock = threading.Lock()
            server.ticket_expiry = 0
            server.ticket = ""
            server.testing = threading.Lock()
            server.admin = load_admin(data_dir)
            server.store = Store(data_dir)
            server.store.recover()
            server.jobs = Jobs(server.store, data_dir, generate, workers=workers)
            server.archive = configured_worker(server.store, data_dir)
            if server.archive:
                server.archive.thread.start()
            server.jobs.start()
            try:
                with reader_listener(public_reader_port, server, lan) as reader:
                    server.reader = reader
                    server.reader_urls = []
                    if lan and reader and not container:
                        try:
                            addresses = socket.gethostbyname_ex(socket.gethostname())[2]
                        except OSError:
                            addresses = []
                        server.reader_urls = [f"http://{ip}:{reader.server_port}" for ip in addresses
                                              if not ip.startswith("127.")]
                    yield server
            finally:
                server.jobs.close()
                if server.archive:
                    server.archive.close()


def login_link(server):
    with server.ticket_lock:
        server.ticket = secrets.token_urlsafe(32)
        server.ticket_expiry = time.monotonic() + 90
        return f"http://127.0.0.1:{server.server_port}/#start/{server.ticket}"


def main():
    parser = argparse.ArgumentParser(description="启动 KOReader 划线深读个人服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--open-browser", action="store_true", help="Open a single-use local login link")
    parser.add_argument("--container", action="store_true", help="Allow admin settings behind a loopback Docker port")
    parser.add_argument("--lan-reader-port", type=int, help="Enable paired devices over HTTP on a trusted LAN")
    parser.add_argument("--public-reader-port", type=int, help="仅在本机回环地址开放 Kindle 阅读接口，供 HTTPS 代理转发")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--certfile", type=Path, help="HTTPS 证书链")
    parser.add_argument("--keyfile", type=Path, help="HTTPS 私钥")
    args = parser.parse_args()
    if args.lan_reader_port is not None and args.public_reader_port is not None:
        parser.error("Choose one reader listener")
    if args.open_browser and (args.host != "127.0.0.1" or args.certfile or args.container):
        parser.error("--open-browser requires a local HTTP listener")
    if not args.host.strip():
        parser.error("没有可绑定的地址，请先连接 Wi-Fi。")
    if bool(args.certfile) != bool(args.keyfile):
        parser.error("--certfile 和 --keyfile 需要成对提供")
    tls = None
    if args.certfile:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(args.certfile, args.keyfile)
    os.umask(0o077)
    from .model import generate
    lan = args.lan_reader_port is not None
    reader_port = args.lan_reader_port if lan else args.public_reader_port
    with service(args.host, args.port, args.data_dir, generate, tls, reader_port, lan=lan,
                 container=args.container) as server:
        print(f"深读服务：{'https' if tls else 'http'}://{args.host}:{server.server_port}", flush=True)
        if server.reader:
            print("Reader / 阅读接口", *server.reader_urls or [f"port {server.reader.server_port}"], flush=True)
        print(f"Admin token / 网页管理凭证 {server.data_dir / 'admin.token'}", flush=True)
        if args.open_browser:
            import webbrowser
            webbrowser.open(login_link(server))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
