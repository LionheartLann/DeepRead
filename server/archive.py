"""Save completed conversations as local Markdown with optional private Git sync."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import unicodedata
from datetime import datetime, timezone

from .archive_git import BOOK, LEGACY, NOTE, note_key
from .store import APIError

BEGIN = "<!-- deepread:begin -->"
END = "<!-- deepread:end -->"
TURN = re.compile(r"^<!-- deepread:turn ([0-9a-f]{64}) -->\r?$", re.M)
LABELS = {
    "zh": dict(untitled="未知书名", author="作者：", chapter="章节：", unknown="未知",
               highlight="原文", conversation="读书对话", notes="我的笔记", parent="接着问",
               model="模型", codex="Codex（型号未记录）", followups="可继续问"),
    "en": dict(untitled="Untitled", author="Author: ", chapter="Chapter: ", unknown="Unknown",
               highlight="Highlight", conversation="Conversation", notes="My notes", parent="Follow-up to",
               model="Model", codex="Codex (model not recorded)", followups="Keep exploring"),
}


def note_language(selection):
    return "en" if selection.get("answer_language") == "en" else "zh"


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def atomic_write(path, content, *, create=False, expected=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        if create:
            # Install the complete note only if the destination is still free.
            os.link(temporary, path)
        else:
            if expected is not None and path.read_bytes() != expected:
                raise ValueError("Note changed during archiving. DeepRead will retry.")
            temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def checked_path(repo, path):
    if path.resolve() != path or repo not in path.parents:
        raise ValueError("归档路径包含符号链接。")
    return path


def clean_text(value):
    return str(value or "").replace("<!-- deepread:", "&lt;!-- deepread:").replace("\x00", "")


def one_line(value):
    return " ".join(clean_text(value).split())


def note_stem(value, language="zh"):
    text = unicodedata.normalize("NFC", one_line(value))
    text = re.sub(r"\s*\[\d+\]\s*", "", text)
    if language == "en":
        text = re.sub(r"[/\\:]+", " - ", text)
    else:
        text = text.translate(str.maketrans({"/": "／", "\\": "＼", "?": "？", ":": "："}))
    text = re.sub(r'[\x00-\x1f\x7f"*<>|#\[\]^\u200b\u202a-\u202e\ufeff]+', " ", text)
    text = re.sub(r" +([。，？！、）])", r"\1", " ".join(text.split())).strip(" .")
    # Keep short highlights intact. Prefer a sentence or phrase to a mid-word cut.
    if len(text) > 36:
        sentence = re.search(r'(?:[。！？!?]|\.(?=\s))(?:[”’」』])?', text[:48])
        if sentence:
            text = text[:sentence.end()]
        elif len(text) > 48:
            breaks = [m.start() for m in re.finditer(r"[，；,;（(]", text[:48]) if m.start() >= 12]
            if breaks:
                text = text[:breaks[-1]]
            else:
                space = text.rfind(" ", 20, 48)
                text = text[:space if space != -1 else 48].rstrip(" .") + "…"
    text = " ".join(text.replace("?", " ").split()).strip(" .").rstrip(" 。.")
    if text and text[0] in "“‘「『":
        closing = "”’」』"["“‘「『".index(text[0])]
        text = text[1:].removesuffix(closing).strip(" .").rstrip(" 。.")
    if not text:
        return "Highlight" if language == "en" else "划线笔记"
    if re.match(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", text, re.I):
        return ("Highlight · " if language == "en" else "划线 · ") + text
    return text


def available_path(folder, value, language="zh"):
    stem = note_stem(value, language)
    path = folder / (stem + ".md")
    number = 1
    while path.exists() or path.is_symlink():
        number += 1
        suffix = f" ({number})" if language == "en" else f"（{number}）"
        path = folder / (stem + suffix + ".md")
    return path


def note_files(repo):
    books = checked_path(repo, repo / "Books")
    for folder in books.glob("*--*"):
        if BOOK.fullmatch(folder.relative_to(repo).as_posix()):
            yield from checked_path(repo, folder).glob("*.md")


def index_notes(repo):
    """Look up identity independently of the visible title, including old checkouts."""
    notes = {}
    for path in sorted(note_files(repo)):
        relative = path.relative_to(repo).as_posix()
        if not NOTE.fullmatch(relative) or not checked_path(repo, path).is_file():
            continue
        raw = path.read_bytes()
        key = note_key(relative, raw)
        if key is None:
            if b"<!-- deepread:thread" in raw or (b"<!-- deepread:turn " in raw and
                                                 b"<!-- deepread:begin -->" in raw):
                raise ValueError("深读笔记的会话标记已损坏，已保留原文件。")
            continue
        if key in notes:
            raise ValueError("同一会话存在多篇笔记，请检查 vault。")
        notes[key] = path
    return notes


def note_path(repo, tid, selection=None, *, question="", notes=None):
    found = (index_notes(repo) if notes is None else notes).get(digest(tid))
    if found or selection is None:
        return found
    title = re.sub(r'[^\w\u3400-\u9fff .-]', "_", one_line(selection["title"]), flags=re.UNICODE)
    language = note_language(selection)
    book = (title.strip(". ") or LABELS[language]["untitled"])[:48] + "--" + digest(selection["book_id"])[:12]
    folder = checked_path(repo, repo / "Books" / book)
    if (folder / (digest(tid) + ".md")).exists():
        raise ValueError("旧笔记缺少会话标记，已保留手工修改。")
    return available_path(folder, question or selection["quote"], language)


def thread_marker(key):
    return f"<!-- deepread:thread {key} -->"


def first_question(turns):
    # The built-in "explain" prompt is the same for nearly every selection.
    return next((t["question"] for t in turns if t.get("mode") == "ask" and not t["parent_id"]), "")


def migrate_legacy(repo, store=None):
    """Upgrade archived Markdown even if the change cursor is current or a chat was deleted."""
    if not any(LEGACY.fullmatch(p.name) for p in note_files(repo)):
        return 0
    notes = index_notes(repo)
    ids = {digest(t["id"]): t["id"] for t in store.listing()["threads"]} if store else {}
    count = 0
    for key, path in notes.items():
        if not LEGACY.fullmatch(path.name):
            continue
        raw = path.read_bytes()
        content = raw.decode("utf-8")
        body = content.split(END, 1)[0]
        quote = re.search(r"^## (?:原文|Highlight)\r?\n\s*((?:^>.*(?:\n|$))+)", body, re.M)
        language = "en" if "## Highlight" in body.splitlines() else "zh"
        question = re.search(r"^### (.+)$", body, re.M)
        title = " ".join(line[1:].strip() for line in quote[1].splitlines()) if quote else ""
        if key in ids:
            try:
                thread = store.thread(ids[key])
                language = note_language(thread["selection"])
                title = first_question(thread["turns"]) or title or thread["selection"]["quote"]
            except APIError as exc:
                if exc.status != 410:
                    raise
        if not title and not question:
            raise ValueError("旧笔记中未找到原文或问题，已保留原文件。")
        destination = available_path(path.parent, title or question[1], language)
        if thread_marker(key) not in content.splitlines():
            newline = "\r\n" if BEGIN + "\r\n" in content else "\n"
            content = content.replace(BEGIN + newline, BEGIN + newline + thread_marker(key) + newline, 1)
        if note_key(destination.relative_to(repo).as_posix(), content.encode()) != key:
            raise ValueError("无法验证新笔记的会话标记，已保留原文件。")
        atomic_write(destination, content, create=True)
        if path.read_bytes() != raw:
            raise ValueError("迁移过程中笔记有修改，已保留两个版本。")
        path.unlink()
        count += 1
    return count


def highlight_header(selection):
    labels = LABELS[note_language(selection)]
    title = one_line(selection.get("title")) or labels["untitled"]
    author = one_line(selection.get("author")) or labels["unknown"]
    chapter = one_line(selection.get("chapter")) or labels["unknown"]
    quote = "\n".join("> " + line for line in clean_text(selection["quote"]).splitlines())
    return (f"# {title} · {note_stem(selection['quote'], note_language(selection))}\n\n"
            f"{labels['author']}{author}  \n{labels['chapter']}{chapter}\n\n"
            f"## {labels['highlight']}\n\n{quote}")


def create_note(selection, key):
    labels = LABELS[note_language(selection)]
    return (f"{BEGIN}\n{thread_marker(key)}\n{highlight_header(selection)}\n\n"
            f"## {labels['conversation']}\n\n{END}\n\n## {labels['notes']}\n")


def append_turns(repo, thread, notes=None):
    turns = [turn for turn in thread["turns"] if turn["status"] == "done"]
    if not turns:
        return
    if notes is None:
        notes = index_notes(repo)
    thread_key = digest(thread["id"])
    path = note_path(repo, thread["id"], thread["selection"], question=first_question(turns), notes=notes)
    path.parent.mkdir(parents=True, exist_ok=True)
    create = thread_key not in notes
    content = create_note(thread["selection"], thread_key) if create else checked_path(repo, path).read_bytes().decode()
    if note_key(path.relative_to(repo).as_posix(), content.encode()) != thread_key:
        raise ValueError("笔记会话标记不符，已保留手工修改。")
    before, after = re.split(r"^" + re.escape(END) + r"(?=\r?$)", content, maxsplit=1, flags=re.M)
    seen = set(TURN.findall(before))
    by_id = {t["id"]: t for t in turns}
    labels = LABELS[note_language(thread["selection"])]
    extra = []
    for turn in turns:
        key = digest(turn["id"])
        if key in seen:
            continue
        previous = by_id.get(turn["parent_id"])
        parts = [f"<!-- deepread:turn {key} -->", "### " + one_line(turn["question"])]
        if previous:
            parts.append(labels["parent"] + " · " + one_line(previous["question"]))
        parts.append(clean_text(turn["answer"]).strip())
        if turn.get("model"):
            model = labels["codex"] if turn["model"] == "codex" else one_line(turn["model"])
            parts.append(labels["model"] + " · " + model)
        if turn.get("sources"):
            parts.extend(one_line(source.get("url")) for source in turn["sources"] if source.get("url"))
        if turn.get("followups"):
            parts.append(labels["followups"] + "\n" + "\n".join("- " + one_line(q) for q in turn["followups"]))
        extra.append("\n\n".join(parts))
    if extra:
        addition = "\n\n".join(extra) + "\n\n"
        if BEGIN + "\r\n" in before:
            addition = addition.replace("\n", "\r\n")
        atomic_write(path, before + addition + END + after, create=create,
                     expected=None if create else content.encode())
        notes[thread_key] = path


def materialize(store, repo, cursor):
    notes = None
    while True:
        page = store.changes(cursor)
        for tid in dict.fromkeys(change["thread_id"] for change in page["changes"]):
            try:
                thread = store.thread(tid)
            except APIError as exc:
                if exc.status != 410:
                    raise
                # The archive is a personal notebook: deleting a chat does not erase annotations.
                continue
            if notes is None:
                notes = index_notes(repo)
            append_turns(repo, thread, notes)
        cursor = page["cursor"]
        if not page["more"]:
            return cursor


class ArchiveWorker:
    def __init__(self, store, data_dir, repo, *, mode="git"):
        if mode not in ("local", "git"):
            raise ValueError("Unknown archive mode. Use local or git.")
        self.mode = mode
        self.check_legacy = True
        self.store = store
        self.repo = repo
        self.state_path = data_dir / ("archive-" + digest(str(repo))[:16] + ".json")
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.state["mode"] = self.mode
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, name="deepread-archive", daemon=True)

    def run_once(self):
        if self.mode == "local":
            self.repo.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self.check_legacy:
                migrate_legacy(self.repo, self.store)
                self.check_legacy = False
            self.state["cursor"] = materialize(self.store, self.repo, self.state.get("cursor", 0))
            return

        from .archive_git import sync
        if not (self.repo / ".git").is_dir():
            raise ValueError("归档目录需要是专用 Git 仓库的根目录。")
        prepared = False

        def prepare():
            nonlocal prepared
            prepared = True
            migrate_legacy(self.repo, self.store)
            self.state["cursor"] = materialize(self.store, self.repo, self.state.get("cursor", 0))

        try:
            sync(self.repo, prepare=prepare)
        except RuntimeError:
            # A network failure must not stop local archiving. Defer the bulk
            # rename until a successful pull, so remote annotations are included.
            if not prepared:
                self.state["cursor"] = materialize(self.store, self.repo, self.state.get("cursor", 0))
            raise

    def run(self):
        while True:
            closing = self.stop.is_set()
            if closing and self.mode == "git":
                return
            previous = self.state.copy()
            try:
                self.run_once()
                self.state.update(status="synced", message="")
                if self.mode == "git" or self.state != previous:
                    self.state["synced_at"] = datetime.now(timezone.utc).isoformat()
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
                self.state.update(status="pending", message=str(exc)[:400])
            if self.state != previous:
                try:
                    atomic_write(self.state_path, json.dumps(self.state, ensure_ascii=False))
                except OSError as exc:
                    self.state.update(status="pending", message=str(exc)[:400])
            if closing:
                return
            self.stop.wait(1 if self.mode == "local" else 45)

    def close(self):
        self.stop.set()
        self.thread.join()


def configured_worker(store, data_dir):
    config = data_dir / "archive.json"
    local = os.environ.get("DEEPREAD_NOTES_DIR")
    if local or not config.exists():
        repo = Path(local).expanduser() if local else data_dir / "notes"
        return ArchiveWorker(store, data_dir, repo.resolve(), mode="local")
    settings = json.loads(config.read_text())
    repo = Path(settings["repo"]).expanduser().resolve()
    return ArchiveWorker(store, data_dir, repo, mode=settings.get("mode", "git"))


def main():
    parser = argparse.ArgumentParser(description="Save DeepRead notes in a local folder or private GitHub checkout")
    parser.add_argument("repo", metavar="DIRECTORY", type=Path, help="Dedicated notes folder or Git checkout")
    parser.add_argument("--local", action="store_true", help="Save Markdown here without Git or network access")
    parser.add_argument("--data-dir", default=Path.home()/".local/share/koreader-deepread", type=Path)
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()
    if args.local:
        repo.mkdir(mode=0o700, parents=True, exist_ok=True)
    else:
        if not (repo/".git").is_dir():
            parser.error("Select a private GitHub checkout or use --local for a folder.")
        from .archive_git import sync
        sync(repo)
    data = args.data_dir.expanduser()
    data.mkdir(mode=0o700, exist_ok=True, parents=True)
    settings = {"repo": str(repo), "mode": "local" if args.local else "git"}
    atomic_write(data/"archive.json", json.dumps(settings, ensure_ascii=False))
    print("Restart DeepRead to save notes in", repo)
    if os.environ.get("DEEPREAD_NOTES_DIR"):
        print("DEEPREAD_NOTES_DIR overrides this setting until unset.")


if __name__ == "__main__":
    main()
