from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from playwright.sync_api import sync_playwright
from threading import Thread
import argparse

parser = argparse.ArgumentParser(description="Check the static demo with no external assets")
parser.add_argument("--channel", choices=("chrome", "chromium"), default="chrome")
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--published", action="store_true")
args = parser.parse_args()
out = args.out
out.mkdir(parents=True, exist_ok=False)
doc=Path.cwd()/"docs"
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*a):
        pass

with ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=doc)) as h, sync_playwright() as p:
    Thread(target=h.serve_forever,daemon=True).start()
    browser=p.chromium.launch(channel=args.channel,headless=True)
    origin=f"http://127.0.0.1:{h.server_port}"
    if args.published:
        origin = "https://lionheartlann.github.io/DeepRead"
    for size in [(1440,980),(390,844),(320,586),(810,900),(1280,720)]:
        for lang in ["en","zh"]:
            page=browser.new_page(viewport={"width":size[0],"height":size[1]},accept_downloads=True)
            page.set_default_timeout(20000 if args.published else 5000)
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.on('request',lambda r: errors.append(r.url) if not r.url.startswith(origin) else None)
            page.goto(origin+f'/demo/?lang={lang}')
            page.on("dialog",lambda dialog:dialog.accept())
            def check(name):
                assert not errors,errors
                assert page.evaluate('document.body.scrollWidth <= innerWidth'),(size,lang,name)
                if size[0] in (1440,390,810,1280):
                    page.screenshot(path=out/f'{lang}-{size[0]}-{name}.png',full_page=True)
                    (out/f'{lang}-{size[0]}-{name}.aria.txt').write_text(page.locator("body").aria_snapshot(),encoding="utf-8")
            check('book')
            page.click('#explain')
            assert page.locator('#choices button').count()==8
            check('explain')
            page.locator('#choices button').first.click()
            page.locator('#choices button').first.click()
            check('third')
            page.click('#previous')
            page.locator('#choices button').nth(1).click()
            page.click('#markdown')
            msg='--- A personal note. 我的手记。📝 <script>throw 1</script>'
            page.fill('#notes',msg)
            check('markdown')
            def test_download():
                with page.expect_download() as d:
                    page.click('#save')
                dl=d.value
                assert dl.suggested_filename.endswith('.md')
                content=dl.path().read_text()
                assert msg in content and content==page.locator('#text').text_content()
                assert content.count("### ")==4 and content.count("#2_")==2,content
            test_download()
            page.click('#language')
            test_download()
            page.click('#previous')
            page.click('#reset')
            page.click('#markdown')
            assert not page.locator('#notes').input_value() and '### ' not in page.locator('#text').text_content()
            page.click('#previous')
            page.click('#highlight')
            answers=set()
            for index in range(8):
                button=page.locator('#choices button').nth(index)
                question=button.inner_text()
                button.click()
                assert page.locator('#question').inner_text()==question
                answers.add(page.locator('#answer').inner_text())
                assert page.locator('#choices button').count()>=2
                page.click('#previous')
            assert len(answers)==8
            page.locator('#choices button').first.click()
            page.click('#markdown')
            assert page.locator('#text').text_content().count("### ")==9
            assert not errors,errors
            print("PASS",size,lang,flush=True)
            page.close()
    browser.close()
    h.shutdown()
