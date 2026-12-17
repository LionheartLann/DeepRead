"""Durable conversations and pairing for a single-reader service."""

import contextlib
import hashlib
import json
import re
import secrets
import sqlite3
import time


class APIError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,180}", value):
        raise APIError(400, "记录编号无效。")
    return value


def text(value, field, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise APIError(400, f"字段 {field} 无效或过长。")
    return value


def selection_data(value):
    if not isinstance(value, dict):
        raise APIError(400, "缺少选段。")
    limits = dict(book_id=512, title=1000, author=1000, chapter=3000,
                  anchor=8192, quote=40000, context=40000)
    selection = {key: text(value.get(key, ""), key, limit, key in {"book_id", "quote", "anchor"})
                 for key, limit in limits.items()}
    if "language" in value:
        selection["language"] = text(value["language"], "language", 64)
    for field in ("ui_language", "answer_language"):
        if field in value:
            if value[field] not in ("en", "zh"):
                raise APIError(400, "Use en or zh for " + field)
            selection[field] = value[field]
    if "reading_mode" in value:
        from .model import reading_modes
        if value["reading_mode"] not in [item["id"] for item in reading_modes()]:
            raise APIError(400, "Unknown reading mode / 未知阅读模式")
        selection["reading_mode"] = value["reading_mode"]
    return selection


def turn_value(row):
    result = dict(row)
    for key in ("followups", "sources"):
        result[key] = json.loads(result[key])
    return result


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Store:
    def __init__(self, data_dir):
        self.path = data_dir / "chats.sqlite3"
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS threads(
                    id TEXT PRIMARY KEY, selection TEXT NOT NULL,
                    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
                    seq INTEGER NOT NULL DEFAULT 0, deleted INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS turns(
                    id TEXT PRIMARY KEY, thread_id TEXT NOT NULL REFERENCES threads(id),
                    parent_id TEXT REFERENCES turns(id), question TEXT NOT NULL, mode TEXT NOT NULL,
                    status TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '',
                    followups TEXT NOT NULL DEFAULT '[]', sources TEXT NOT NULL DEFAULT '[]',
                    model TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS turns_thread ON turns(thread_id);
                CREATE INDEX IF NOT EXISTS turns_status ON turns(status);
                CREATE TABLE IF NOT EXISTS changes(
                    seq INTEGER PRIMARY KEY, thread_id TEXT NOT NULL,
                    turn_id TEXT, deleted INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS devices(
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pairing(
                    code_hash TEXT PRIMARY KEY, name TEXT NOT NULL,
                    expires_at INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0
                );
            """)
        with self.db(write=True) as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(turns)")}
            for column in ("retry_count", "retry_at"):
                if column not in columns:
                    db.execute(f"ALTER TABLE turns ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")

    @contextlib.contextmanager
    def db(self, write=False):
        conn = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def notify(db, thread_id, turn_id=None, deleted=False):
        seq = db.execute("INSERT INTO changes(thread_id,turn_id,deleted) VALUES(?,?,?)",
                         (thread_id, turn_id, int(deleted))).lastrowid
        db.execute("UPDATE threads SET updated_at=?,seq=? WHERE id=?",
                   (int(time.time()), seq, thread_id))

    @staticmethod
    def active_thread(db, thread_id):
        row = db.execute("SELECT * FROM threads WHERE id=?", (thread_id,)).fetchone()
        if row is None:
            raise APIError(404, "尚未找到该对话。")
        if row["deleted"]:
            raise APIError(410, "这段对话已删除。")
        return row

    def submit(self, body):
        tid = identifier(body.get("thread_id"))
        qid = identifier(body.get("id"))
        parent = body.get("parent_id") or None
        if parent is not None:
            identifier(parent)
        mode = body.get("mode", "ask")
        if mode not in ("explain", "ask", "rephrase"):
            raise APIError(400, "未知提问方式。")
        question = text(body.get("question", ""), "question", 8000, required=True)
        supplied = selection_data(body["selection"]) if body.get("selection") is not None else None
        stamp = int(time.time())
        with self.db(write=True) as db:
            thread = db.execute("SELECT * FROM threads WHERE id=?", (tid,)).fetchone()
            if thread is not None and thread["deleted"]:
                raise APIError(410, "这段对话已删除。")
            if thread is not None and supplied:
                original = json.loads(thread["selection"])
                if any(original[key] != supplied[key] for key in ("book_id", "anchor", "quote")):
                    raise APIError(409, "这条对话已关联其他选段。")
            prior = db.execute("SELECT * FROM turns WHERE id=?", (qid,)).fetchone()
            if prior:
                if (prior["thread_id"], prior["parent_id"], prior["mode"], prior["question"]) != (
                        tid, parent, mode, question):
                    raise APIError(409, "提问编号已用于另一条请求。")
                return turn_value(prior)
            if thread is None:
                if parent is not None or supplied is None:
                    raise APIError(400, "新对话需要选段和首问。")
                db.execute("INSERT INTO threads(id,selection,created_at,updated_at) VALUES(?,?,?,?)",
                           (tid, json.dumps(supplied, ensure_ascii=False), stamp, stamp))
            else:
                ancestor = db.execute("SELECT status FROM turns WHERE id=? AND thread_id=?",
                                      (parent, tid)).fetchone()
                if not ancestor or ancestor["status"] != "done":
                    raise APIError(409, "请从此对话内的一条已完成回答继续。")
            db.execute("""INSERT INTO turns(id,thread_id,parent_id,question,mode,status,created_at)
                          VALUES(?,?,?,?,?,'pending',?)""", (qid, tid, parent, question, mode, stamp))
            self.notify(db, tid, qid)
            return turn_value(db.execute("SELECT * FROM turns WHERE id=?", (qid,)).fetchone())

    def claim(self):
        with self.db(write=True) as db:
            row = db.execute("""SELECT * FROM turns WHERE status='pending' AND retry_at<=?
                                ORDER BY rowid LIMIT 1""", (int(time.time()),)).fetchone()
            if row is None:
                return None
            thread = self.active_thread(db, row["thread_id"])
            db.execute("UPDATE turns SET status='running' WHERE id=?", (row["id"],))
            self.notify(db, row["thread_id"], row["id"])
            ancestors = []
            parent = row["parent_id"]
            while parent is not None and len(ancestors) < 16:
                entry = db.execute("SELECT * FROM turns WHERE id=?", (parent,)).fetchone()
                ancestors.append(turn_value(entry))
                parent = entry["parent_id"]
            return turn_value(row), json.loads(thread["selection"]), ancestors[::-1]

    def next_job_wait(self):
        with self.db() as db:
            due = db.execute("SELECT min(retry_at) FROM turns WHERE status='pending'").fetchone()[0]
            return 30 if due is None else max(0, min(30, due - time.time()))

    def defer(self, turn_id, delay):
        with self.db(write=True) as db:
            row = db.execute("SELECT thread_id FROM turns WHERE id=? AND status='running'",
                             (turn_id,)).fetchone()
            if row is not None:
                db.execute("""UPDATE turns SET status='pending',retry_count=retry_count+1,retry_at=?
                              WHERE id=?""", (int(time.time()) + delay, turn_id))
                self.notify(db, row["thread_id"], turn_id)

    def finish(self, turn_id, result=None, error=""):
        with self.db(write=True) as db:
            row = db.execute("SELECT thread_id FROM turns WHERE id=? AND status='running'",
                             (turn_id,)).fetchone()
            if row is None:
                return
            result = result or {}
            db.execute("""UPDATE turns SET status=?,answer=?,followups=?,sources=?,model=?,error=?,retry_at=0
                          WHERE id=?""",
                       ("error" if error else "done", result.get("answer", ""),
                        json.dumps(result.get("followups", []), ensure_ascii=False),
                        json.dumps(result.get("sources", []), ensure_ascii=False),
                        result.get("model", ""), error, turn_id))
            self.notify(db, row["thread_id"], turn_id)

    def recover(self):
        with self.db(write=True) as db:
            rows = db.execute("SELECT id,thread_id FROM turns WHERE status='running'").fetchall()
            db.execute("UPDATE turns SET status='error',error=? WHERE status='running'",
                       ("服务重启，上次请求结果未知。手动重试可能再次消耗额度。",))
            for row in rows:
                self.notify(db, row["thread_id"], row["id"])

    def retry(self, qid):
        with self.db(write=True) as db:
            row = db.execute("SELECT * FROM turns WHERE id=?", (qid,)).fetchone()
            if row is None:
                raise APIError(404, "未找到提问。")
            if row["status"] == "error":
                db.execute("UPDATE turns SET status='pending',error='',retry_count=0,retry_at=0 WHERE id=?", (qid,))
                self.notify(db, row["thread_id"], qid)
            return turn_value(db.execute("SELECT * FROM turns WHERE id=?", (qid,)).fetchone())

    def get_turn(self, qid):
        with self.db() as db:
            row = db.execute("SELECT * FROM turns WHERE id=?", (qid,)).fetchone()
            if not row:
                raise APIError(404, "未找到提问。")
            return turn_value(row)

    def thread(self, tid):
        with self.db() as db:
            db.execute("BEGIN")
            row = self.active_thread(db, tid)
            turns = db.execute("SELECT * FROM turns WHERE thread_id=? ORDER BY rowid", (tid,))
            return {"id": tid, "selection": json.loads(row["selection"]),
                    "turns": [turn_value(t) for t in turns], "updated_at": row["updated_at"]}

    def listing(self):
        with self.db() as db:
            db.execute("BEGIN")
            rows = db.execute("""SELECT h.id,h.selection,h.created_at,h.updated_at,h.seq,
                                 coalesce(max(t.created_at),h.created_at) AS last_question_at,
                                 count(CASE WHEN t.status='done' AND trim(t.answer)<>'' THEN 1 END) AS done,
                                 count(CASE WHEN t.status='pending' THEN 1 END) AS pending,
                                 count(CASE WHEN t.status='running' THEN 1 END) AS running,
                                 count(CASE WHEN t.status='error' THEN 1 END) AS error
                                 FROM threads h LEFT JOIN turns t ON t.thread_id=h.id
                                 WHERE h.deleted=0 GROUP BY h.id ORDER BY h.seq DESC""")
            summaries = []
            for row in rows:
                item = dict(row)
                item["selection"] = json.loads(item["selection"])
                item["turn_counts"] = {key: item.pop(key) for key in ("done", "pending", "running", "error")}
                summaries.append(item)
            cursor = db.execute("SELECT coalesce(max(seq),0) FROM changes").fetchone()[0]
            return {"threads": summaries, "cursor": cursor}

    def delete(self, tid):
        with self.db(write=True) as db:
            row = db.execute("SELECT deleted FROM threads WHERE id=?", (tid,)).fetchone()
            if row is None:
                raise APIError(404, "未找到对话。")
            if not row["deleted"]:
                db.execute("DELETE FROM turns WHERE thread_id=?", (tid,))
                db.execute("UPDATE threads SET deleted=1, selection='{}' WHERE id=?", (tid,))
                self.notify(db, tid, deleted=True)
        return {"ok": True}

    def changes(self, since):
        with self.db() as db:
            rows = db.execute("SELECT * FROM changes WHERE seq>? ORDER BY seq LIMIT 501",
                              (since,)).fetchall()
            page = rows[:500]
            return {"cursor": page[-1]["seq"] if page else since, "more": len(rows) > len(page),
                    "changes": [dict(row, deleted=bool(row["deleted"])) for row in page]}

    def pairing_code(self, name):
        name = text(name or "阅读设备", "name", 100)
        code = f"{secrets.randbelow(100_000_000):08d}"
        expires = int(time.time()) + 300
        with self.db(write=True) as db:
            db.execute("DELETE FROM pairing")
            db.execute("INSERT INTO pairing(code_hash,name,expires_at) VALUES(?,?,?)",
                       (digest(code), name, expires))
        return {"code": code, "expires_at": expires}

    def pair(self, code):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.db(write=True) as db:
            db.execute("DELETE FROM pairing WHERE expires_at<=? OR attempts>=10", (now,))
            row = db.execute("SELECT * FROM pairing WHERE code_hash=?", (digest(code),)).fetchone()
            if row:
                db.execute("DELETE FROM pairing WHERE code_hash=?", (row["code_hash"],))
                db.execute("INSERT INTO devices VALUES(?,?,?,?)",
                           (secrets.token_hex(12), row["name"], digest(token), now))
            else:
                db.execute("UPDATE pairing SET attempts=attempts+1")
        if not row:
            raise APIError(401, "配对码已使用、无效或过期。")
        return {"token": token}

    def authorized(self, token):
        with self.db() as db:
            return db.execute("SELECT 1 FROM devices WHERE token_hash=?", (digest(token),)).fetchone() is not None

    def devices(self):
        with self.db() as db:
            return {"devices": [dict(row) for row in db.execute(
                "SELECT id,name,created_at FROM devices ORDER BY created_at DESC")]}

    def revoke(self, device_id):
        with self.db(write=True) as db:
            db.execute("DELETE FROM devices WHERE id=?", (device_id,))
        return {"ok": True}
