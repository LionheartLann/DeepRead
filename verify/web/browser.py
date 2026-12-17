"""Exercise the browser and phone against an isolated DeepRead service."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright

from server.app import login_link, service


def sample(selection, history, question, mode, data_dir):
    english = selection["answer_language"] == "en"
    return {
        "answer": ("On the western shore, ships still need the light." if english else "西岸的船仍需灯塔引路。"),
        "model": "Fixture",
        "followups": ["Who pays?", "What changed?"] if english else ["谁出钱？", "局势如何改变？"],
        "sources": [],
    }


def check_layout(page, output, name):
    if output:
        page.screenshot(path=output / (name + ".png"))
        (output / (name + ".aria.txt")).write_text(page.locator("body").aria_snapshot(), encoding="utf-8")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), name


def download(page, button):
    with page.expect_download() as event:
        page.locator(".trail").get_by_role("button", name=button).click()
    return event.value.path().read_text(encoding="utf-8")


def exercise(browser, server, lang, output):
    en = lang == "en"
    errors = []
    desktop = browser.new_page(locale=lang, viewport={"width": 1280, "height": 900})
    phone = browser.new_page(locale=lang, viewport={"width": 375, "height": 780}, is_mobile=True)
    for page in (desktop, phone):
        page.set_default_timeout(9000)
        page.on("pageerror", lambda error: errors.append(str(error)))
    desktop.goto(login_link(server))
    expect(desktop.locator("#start")).to_be_visible()
    assert "#start/" not in desktop.url
    expect(desktop.locator("#answerLang")).to_have_value(lang)
    check_layout(desktop, output, lang + "-desktop")

    desktop.click("#navSettings")
    desktop.select_option("#provider", "ollama")
    desktop.fill("#model", "lighthouse")
    desktop.click("#modelForm button")
    expect(desktop.locator("#engine")).to_contain_text("lighthouse")
    desktop.click("#test")
    expect(desktop.locator("#result")).to_contain_text("Fixture")
    assert not server.store.listing()["threads"]
    desktop.click("#pair")
    expect(desktop.locator("#pairCode")).to_have_text(re.compile(r"^\d{8}"))
    code = desktop.inner_text("#pairCode")[:8]

    desktop.click("#navLibrary")
    title = "https://example.org/" + "a" * 80
    quote = "Our lighthouse has two keepers." if en else "这座灯塔有两位守塔人。"
    initial = "Explain this" if en else "展开讲讲"
    handoff = urlencode(dict(title=title, quote=quote))
    desktop.goto(f"http://127.0.0.1:{server.server_port}/?source=extension#clip/{handoff}")
    expect(desktop.locator("#quote")).to_have_value(quote)
    assert desktop.url.endswith("#new")
    assert not server.store.listing()["threads"]
    desktop.select_option("#mode", "history")
    check_layout(desktop, output, lang + "-before")
    desktop.click("#begin")
    expect(desktop.locator(".answer")).to_have_count(1, timeout=9000)
    expect(desktop.locator(".turn h3")).to_have_text(initial)
    first = server.store.listing()["threads"][0]
    assert first["selection"]["reading_mode"] == "history"
    assert first["selection"]["answer_language"] == lang
    desktop.locator(".suggestions button").first.click()
    expect(desktop.locator(".answer")).to_have_count(2, timeout=9000)
    desktop.locator(".suggestions button").nth(1).click()
    expect(desktop.locator(".answer")).to_have_count(3, timeout=9000)
    expect(desktop.locator(".trail ol > li > ol > li")).to_have_count(2)
    check_layout(desktop, output, lang + "-branches")
    markdown = download(desktop, "Markdown")
    assert quote in markdown and ("Who pays?" if en else "谁出钱？") in markdown
    canvas = json.loads(download(desktop, "Obsidian Canvas"))
    if output:
        (output / (lang + "-trail.md")).write_text(markdown, encoding="utf-8")
        (output / (lang + "-trail.canvas")).write_text(json.dumps(canvas, ensure_ascii=False), encoding="utf-8")
    assert len(canvas["nodes"]) == 4
    assert sorted(Counter(edge["fromNode"] for edge in canvas["edges"]).values()) == [1, 2]

    phone.goto(f"http://127.0.0.1:{server.reader.server_port}/")
    phone.fill("#credential", code)
    phone.click("#loginForm button")
    phone.click(".thread-link")
    expect(phone.locator(".answer")).to_have_count(3)
    expect(phone.locator(".danger")).to_have_count(0)
    check_layout(phone, output, lang + "-phone")
    expect(phone.locator("#libraryCount")).to_have_text("1 book · 1 highlight" if en else "1 本书 · 1 段划线")
    phone.locator(".actions").filter(has_text="Reply here" if en else "从这一轮追问").first.locator("button").last.click()
    reply = "How much oil?" if en else "需要多少油？"
    phone.fill("#question", reply)
    phone.click("#send")
    expect(phone.locator(".answer")).to_have_count(4, timeout=9000)
    expect(desktop.locator(".turn h3").last).to_have_text(reply, timeout=9000)
    turns = server.store.thread(first["id"])["turns"]
    assert all(turn["parent_id"] == turns[0]["id"] for turn in turns[1:])
    phone.click("#navSettings")
    expect(phone.locator("#privileges")).to_be_visible()
    expect(phone.locator("#modelForm")).to_be_hidden()
    assert phone.request.get(phone.url.split("#")[0] + "api/config").status == 404

    phone.click("#navLibrary")
    phone.click("#new")
    check_layout(phone, output, lang + "-import")
    expect(phone.locator("#start a[href='#settings']")).to_be_hidden()
    phone.click("#clippings summary")
    second = "The old lighthouse faced east." if en else "旧灯塔朝东。"
    clippings = (
        "\ufeffOther\n- Your Highlight on page 3\n\nUnselected passage\n==========\n"
        "Harbor\n- Your Note on page 7\n\nUnselected note\n==========\n"
        "Harbor\n- " + ("Your Highlight on page 7" if en else "您在第 7 页的标注") +
        "\n\n" + second + "\n==========\n"
    ).replace("\n", "\r\n")
    phone.set_input_files("#file", {"name": "My Clippings.txt", "mimeType": "text/plain",
                                    "buffer": clippings.encode("utf-8")})
    expect(phone.locator("#choices option")).to_have_count(3)
    phone.select_option("#choices", "1")
    expect(phone.locator("#quote")).to_have_value(second)
    assert len(server.store.listing()["threads"]) == 1
    custom = "Why face east?" if en else "为何朝东？"
    phone.fill("#first", custom)
    phone.click("#begin")
    expect(phone.locator(".turn h3")).to_have_text(custom)
    expect(phone.locator(".answer")).to_have_count(1, timeout=9000)
    phone.click(".trail summary")
    expect(phone.locator(".trail a")).to_contain_text(title)
    phone.click(".trail a")
    expect(phone.locator(".quote")).to_have_text(quote)
    assert sorted(entry["selection"]["quote"] for entry in server.store.listing()["threads"]) == sorted([quote, second])
    check_layout(phone, output, lang + "-return")
    assert not errors, errors
    desktop.close()
    phone.close()
    print(f"PASS {lang} desktop and paired phone, 2 highlights, 5 turns, Markdown and Canvas")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--channel", choices=["chrome", "chromium"], default="chrome")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright, patch.dict(os.environ):
        for key in list(os.environ):
            if key.startswith("DEEPREAD_"):
                del os.environ[key]
        browser = playwright.chromium.launch(channel=args.channel)
        for lang in ("en", "zh"):
            with TemporaryDirectory() as tmp, service("127.0.0.1", 0, tmp, sample, public_reader_port=0, lan=True) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    exercise(browser, server, lang, args.screenshots)
                finally:
                    server.shutdown()
                    thread.join()
        browser.close()


if __name__ == "__main__":
    main()
