import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.archive import (ArchiveWorker, append_turns, digest, migrate_legacy, note_path,
                            thread_marker)
from server.store import Store


class ObsidianNotes(unittest.TestCase):
    def test_second_turn_preserves_user_text_and_is_idempotent(self):
        thread = {"id":"t1","selection":{"title":"同盟 / 访谈", "author":"作者", "book_id":"b1",
                  "chapter":"第一章", "quote":"原句。\n接下一句。"},"turns":[]}
        def answer(key, parent):
            return {"id":key,"parent_id":parent,"question":key,"status":"done","answer":"回复"+key,
                    "sources":[],"followups":["为什么？","举个例子？"]}

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            thread["turns"].append(answer("q1",None))
            append_turns(root,thread)
            path = note_path(root,"t1",thread["selection"])
            content = path.read_text()
            self.assertIn("> 原句。\n> 接下一句。",content)
            path.write_text(content.replace("回复q1","读者订正的一句话") + "\n我自己的手记\n")
            thread["turns"].append(answer("q2","q1"))
            append_turns(root,thread)
            updated = path.read_text()
            self.assertIn("读者订正的一句话",updated)
            self.assertIn("接着问 · q1",updated)
            self.assertTrue(updated.endswith("我自己的手记\n"))
            append_turns(root,thread)
            self.assertEqual(updated,path.read_text())


class ReadableFilenames(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.repo = self.root / "vault"
        self.repo.mkdir()
        self.selection = dict(book_id="book", title="史记", author="司马迁", chapter="列传",
                              anchor="p1", quote="永平寺修行")

    def thread(self, tid="t1", mode="explain"):
        turn = dict(id=tid + "-q", parent_id=None, mode=mode, question="为什么？",
                    status="done", answer="初次解释")
        return dict(id=tid, selection=self.selection, turns=[turn])

    def legacy(self, tid="t1"):
        folder = note_path(self.repo, tid, self.selection).parent
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (digest(tid) + ".md")
        path.write_bytes((
            "<!-- deepread:begin -->\r\n# 史记\r\n\r\n## 原文\r\n\r\n> 首行\r\n> 次行\r\n\r\n"
            f"## 读书对话\r\n\r\n<!-- deepread:turn {digest(tid + '-q')} -->\r\n\r\n"
            "### 为什么？\r\n\r\n读者订正\r\n\r\n<!-- deepread:end -->\r\n\r\n## 我的笔记\r\n手记\r\n"
        ).encode())
        return path

    def test_explain_uses_selection_and_custom_ask_uses_question(self):
        append_turns(self.repo, self.thread())
        append_turns(self.repo, self.thread("t2", mode="ask"))
        self.assertEqual(note_path(self.repo, "t1").name, "永平寺修行.md")
        self.assertEqual(note_path(self.repo, "t2").name, "为什么？.md")

    def test_english_note_follows_answer_language_and_preserves_reader_edits(self):
        self.selection.update(answer_language="en", ui_language="zh", title="Night watch",
                              author="A. Reader", chapter="Signals",
                              quote="The lamp flashes twice. The deckhand waits for the next burst.")
        thread = self.thread()
        thread["turns"][0].update(question="Explain this", answer="It is a code.",
                                  followups=["Who reads it?"], model="small")
        append_turns(self.repo, thread)
        path = note_path(self.repo, "t1")
        self.assertEqual(path.name, "The lamp flashes twice.md")
        content = path.read_text()
        for phrase in ("Author: A. Reader", "Chapter: Signals", "## Highlight", "## Conversation",
                       "Model · small", "Keep exploring", "## My notes"):
            self.assertIn(phrase, content)
        path.write_text(content + "A handwritten note.\n")
        thread["turns"].append(dict(id="q2", parent_id="t1-q", mode="ask", status="done",
                                    question="Who reads it?", answer="The navigator."))
        append_turns(self.repo, thread)
        self.assertIn("Follow-up to · Explain this", path.read_text())
        self.assertTrue(path.read_text().endswith("A handwritten note.\n"))

    def test_english_question_uses_safe_filename_and_collision_suffix(self):
        self.selection.update(answer_language="en", title="", quote="***")
        for tid in ("first", "second"):
            thread = self.thread(tid, "ask")
            thread["turns"][0]["question"] = "Why does it flash?"
            append_turns(self.repo, thread)
        self.assertEqual(note_path(self.repo, "first").name, "Why does it flash.md")
        self.assertEqual(note_path(self.repo, "second").name, "Why does it flash (2).md")
        self.assertEqual(note_path(self.repo, "third", self.selection).name, "Highlight.md")
        self.assertTrue(note_path(self.repo, "first").parent.name.startswith("Untitled--"))

    def test_unicode_and_unsafe_characters_stay_inside_book_folder(self):
        folder = note_path(self.repo, "t1", self.selection).parent
        for n, quote in enumerate(['../../路径\\A:\n B? #|*<>[]"', "CON", "...", "📚" * 300]):
            with self.subTest(quote=quote[:16]):
                self.selection["quote"] = quote
                tid = str(n)
                append_turns(self.repo, self.thread(tid))
                path = note_path(self.repo, tid)
                self.assertEqual(path.parent, folder)
                self.assertNotRegex(path.name, r'(^\.|^CON\.|[\x00-\x1f/\\:*?"<>|#\[\]])')
                self.assertLessEqual(len(path.name.encode()), 255)
                self.assertIn(quote.splitlines()[0], path.read_text())

    def test_collision_skips_unrelated_file_and_keeps_threads_separate(self):
        occupied = note_path(self.repo, "t1", self.selection)
        occupied.parent.mkdir(parents=True)
        occupied.write_text("私人笔记")
        for tid in ("t1", "t2", "t1"):
            append_turns(self.repo, self.thread(tid))
        self.assertEqual(occupied.read_text(), "私人笔记")
        self.assertEqual(note_path(self.repo, "t1").name, "永平寺修行（2）.md")
        self.assertEqual(note_path(self.repo, "t2").name, "永平寺修行（3）.md")

    def test_duplicate_or_damaged_identity_stops_writes(self):
        append_turns(self.repo, self.thread())
        path = note_path(self.repo, "t1")
        copy = path.with_name("副本.md")
        copy.write_bytes(path.read_bytes())
        with self.assertRaises(ValueError):
            append_turns(self.repo, self.thread())
        copy.unlink()
        broken = path.read_text().replace(thread_marker(digest("t1")), "<!-- deepread:thread ? -->")
        path.write_text(broken)
        with self.assertRaises(ValueError):
            append_turns(self.repo, self.thread())
        self.assertEqual(path.read_text(), broken)
        self.assertEqual(list(path.parent.glob("*.md")), [path])

    def test_legacy_migration_preserves_bytes_and_appends_only_new_answers(self):
        old = self.legacy()
        original = old.read_bytes()
        self.assertEqual(migrate_legacy(self.repo), 1)
        self.assertFalse(old.exists())
        path = note_path(self.repo, "t1")
        self.assertEqual(path.name, "首行 次行.md")
        marker = (thread_marker(digest("t1")) + "\r\n").encode()
        self.assertEqual(path.read_bytes().replace(marker, b"", 1), original)
        self.assertEqual(migrate_legacy(self.repo), 0)
        thread = self.thread()
        thread["turns"].append(dict(id="q2", parent_id="t1-q", mode="ask",
                                    question="还有呢？", status="done", answer="新的回答"))
        append_turns(self.repo, thread)
        append_turns(self.repo, thread)
        text = path.read_bytes().decode()
        self.assertIn("读者订正", text)
        self.assertNotIn("初次解释", text)
        self.assertEqual(text.count("新的回答"), 1)
        self.assertTrue(text.endswith("手记\r\n"))
        self.assertNotIn("\n", text.replace("\r\n", ""))

    def test_worker_migrates_even_at_latest_cursor_and_keeps_deleted_chat(self):
        (self.repo / ".git").mkdir()
        store = Store(self.root)
        for tid in ("kept", "deleted"):
            store.submit(dict(id=tid + "-q", thread_id=tid, selection=self.selection,
                              mode="ask", question="为什么？"))
            store.claim()
            store.finish(tid + "-q", result={"answer": "初次解释"})
            self.legacy(tid)
        store.delete("deleted")
        worker = ArchiveWorker(store, self.root, self.repo)
        worker.state["cursor"] = store.listing()["cursor"]
        with patch("server.archive_git.sync", side_effect=lambda repo, prepare: prepare()):
            worker.run_once()
        self.assertEqual(note_path(self.repo, "kept").name, "为什么？.md")
        self.assertEqual(note_path(self.repo, "deleted").name, "首行 次行.md")

    def test_offline_write_then_reconnect_and_follow_up_after_manual_rename(self):
        (self.repo / ".git").mkdir()
        store = Store(self.root)
        store.submit(dict(id="q", thread_id="new", selection=self.selection,
                          mode="explain", question="展开讲讲"))
        store.claim()
        store.finish("q", {"answer": "首答"})
        old = self.legacy("archived")
        worker = ArchiveWorker(store, self.root, self.repo)
        with patch("server.archive_git.sync", side_effect=RuntimeError("离线")):
            with self.assertRaisesRegex(RuntimeError, "离线"):
                worker.run_once()
        self.assertTrue(old.exists())
        path = note_path(self.repo, "new")
        self.assertEqual(path.name, "永平寺修行.md")
        renamed = path.rename(path.with_name("我的标题.md"))
        store.submit(dict(id="follow", thread_id="new", parent_id="q",
                          mode="ask", question="还有呢？"))
        store.claim()
        store.finish("follow", {"answer": "新的解释"})
        with patch("server.archive_git.sync", side_effect=lambda repo, prepare: prepare()):
            worker.run_once()
        self.assertFalse(old.exists())
        self.assertEqual(note_path(self.repo, "new"), renamed)
        self.assertFalse(path.exists())
        self.assertEqual(renamed.read_text().count("首答"), 1)
        self.assertIn("新的解释", renamed.read_text())

    def test_symlink_cannot_redirect_note_creation(self):
        outside = self.root / "elsewhere"
        outside.mkdir()
        (self.repo / "Books").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            append_turns(self.repo, self.thread())
        self.assertEqual(list(outside.iterdir()), [])
