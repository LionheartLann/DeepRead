"""Capture the paired browser and render the actual Markdown from a temporary library."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright

from server.app import service
from verify.reader.sample_answers import answer, STORY


def capture(browser, output, lang):
    en = lang == "en"
    with TemporaryDirectory() as tmp, service("127.0.0.1", 0, tmp, answer, public_reader_port=0, lan=True) as srv:
        thread = Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            selection = dict(title="Two Shores" if en else "同盟与共同利益",
                             quote="The treaty stood, but the will to act together changed." if en else "条约仍在，共同行动的意愿却会改变。",
                             author="DeepRead", chapter="The lighthouse" if en else "共同防务",
                             anchor="p1", book_id="sample", answer_language=lang)
            question = "Explain this" if en else "展开讲讲"
            parent = None
            for i in range(3):
                turn = srv.store.submit(dict(id=f"q{i}", thread_id="light", selection=selection, parent_id=parent,
                                             question=question, mode="ask" if parent else "explain"))
                srv.jobs.wake()
                result = srv.jobs.wait_for_turn(turn["id"])
                assert result["status"] == "done"
                question = result["followups"][-1]
                parent = turn["id"]
            page = browser.new_page(locale=lang, viewport=dict(width=390, height=750), device_scale_factor=2)
            page.goto(f"http://127.0.0.1:{srv.reader.server_port}/#thread/light")
            page.fill("#credential", srv.store.pairing_code("Phone")["code"])
            page.click("#loginForm button")
            page.wait_for_selector("#turn-q2")
            page.locator("#question").fill("Would a fixed fee still work?" if en else "固定收费还合适吗？")
            page.locator("#send").scroll_into_view_if_needed()
            page.evaluate("window.scrollTo(0,document.body.scrollHeight-775)")
            page.screenshot(path=output/f"{lang}-phone.png")
            page.close()
            for _ in range(40):
                notes = list(Path(tmp).rglob("*.md"))
                if notes and STORY[lang][2][0] in notes[0].read_text():
                    break
                time.sleep(.1)
            raw = notes[0].read_text()
            assert STORY[lang][2][0] in raw
            rendered = MarkdownIt().render(raw)
            page = browser.new_page(viewport=dict(width=900, height=1100))
            page.set_content("""<!doctype html><meta charset="UTF-8">
<style>
body{background:#fffefa;color:#152d26;font:25px/1.52 Georgia,'Songti SC',serif;margin:60px;overflow-wrap:anywhere}
h1{font-size:38px;line-height:1.2}h2,h3{color:#1b5945;line-height:1.25}
h2{font-size:31px;margin-top:40px}h3{font-size:26px}
blockquote{margin-left:0;border-left:5px solid #d39f37;background:#f9f1d9;padding:14px 22px}
blockquote p{margin:0}small{font:20px system-ui;color:#53675f}
</style>""" + "<small>" + notes[0].name + "</small>" + rendered)
            page.screenshot(path=output/f"{lang}-note.png")
            page.close()
            print("PASS",lang,notes[0].name)
        finally:
            srv.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for language in ("en","zh"):
            capture(browser,args.output,language)
        browser.close()
