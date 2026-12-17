"""Make the DeepRead walkthroughs from the sample EPUB sessions.

Requires Python Playwright with Chromium, FFmpeg with libx264 and ffprobe.
Supply a folder containing reader/{en,zh}-package/ (verify.reader.emulator)
and video/{en,zh}-{phone,note}.png (the matching sample in the browser).
Only use isolated sessions. Check every input for private material.
"""
import argparse
import base64
from html import escape
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


# Screen, seconds, chapter, optional tap bounds in KOReader's 600 x 800 viewport.
SCENES = [
    ("highlight-menu", 3.5, 1, (32, 490, 265, 43)),
    ("submitted", 1.5, 2, (17, 743, 566, 42)),
    ("back-to-book", 2, 2, None),
    ("answer-ready", 2, 3, None),
    ("reading-menu", 1.5, 3, (8, 56, 345, 44)),
    ("first-answer", 3.5, 3, (20, 697, 184, 44)),
    ("first-answer-first-choices", 1.5, 4, None),
    ("first-answer-choices", 2.5, 4, (18, 346, 566, 110)),
    ("followup", 3, 5, (20, 697, 184, 44)),
    ("followup-choices", 2, 5, (18, 346, 566, 110)),
    ("third-answer", 3.5, 5, None),
    ("phone", 4, 6, None),
    ("note", 4.5, 7, None),
]

CAPTIONS = {
    "en": [
        ("Highlight & ask", "Tap Explain.", "Start a conversation with a line from your book."),
        ("In the background", "Keep reading.", "Go back to the page while DeepRead works on your answer."),
        ("Answer ready", "Pick up where\nyou left off.", "Open the book menu to read the answer and see what to ask next."),
        ("First follow-up", "Why would the\neast still pay?", "Pick one of eight questions. No typing needed."),
        ("Second follow-up", "How should they\nsplit the bill?", "Ask another question about the same passage."),
        ("On your phone", "Continue on\nyour phone.", "Pair a browser to open the same conversation."),
        ("Markdown", "Keep the whole\nconversation.", "DeepRead saves the passage and replies in one editable note."),
    ],
    "zh": [
        ("划线提问", "点一下\n「展开讲讲」", "从书里的一句话开始对话。"),
        ("后台回答", "回到书页，\n接着读。", "不用等回答，先读下一段。"),
        ("回答已到", "打开书本菜单", "点「继续上次深读」，查看回答和建议追问。"),
        ("第一次追问", "东岸为什么\n还愿意出钱？", "从八个追问里选一个，点一下就能问。"),
        ("第二次追问", "两岸怎样\n分摊费用？", "沿着刚才的回答再问一步，不必打字。"),
        ("手机浏览器", "换到手机，\n接着聊。", "用配对码打开同一段对话。"),
        ("Markdown", "留下一篇\n能接着写的笔记", "划线和每轮问答都保存在同一个文件里。"),
    ],
}

STYLE = """
* {box-sizing:border-box}
body {margin:0;background:#f7f4e9;color:#163f35;font-family:Helvetica,Arial,"PingFang SC",sans-serif}
main {position:absolute;left:75px;top:74px;bottom:72px;width:570px;display:flex;flex-direction:column;
  justify-content:space-between}
header {display:flex;align-items:center;gap:15px;font: bold 46px Georgia,serif;letter-spacing:-2px}
section {margin-top:-16px}
small {display:block;color:#4f6d5d;font-size:23px;font-weight:bold;line-height:36px;letter-spacing:2px;
  text-transform:uppercase}
strong {display:inline-block;margin-right:20px;color:#184c3c;background:#f5d677;letter-spacing:1px;
  padding:3px 12px;border-radius:4px}
h1 {margin:36px 0 28px;font:76px/1.09 Georgia,"Songti SC",serif;letter-spacing:-3.4px;
  white-space:pre}
:lang(zh) h1 {font-weight:600;letter-spacing:-2px;line-height:1.26}
p {font-size:35px;line-height:1.4;color:#3b554a;max-width:535px;margin:0;text-wrap:pretty}
footer {font-size:23px;color:#486055;line-height:32px}
nav {display:flex;gap:9px;margin-bottom:22px}
nav i {width:63px;height:6px;background:#d5d9cb;border-radius:3px}
nav i.on {background:#205543}
aside {position:absolute;left:698px;width:700px;top:46px;bottom:46px;display:grid;place-items:center}
figure {position:relative;margin:0;box-shadow:0 14px 33px -8px #243c3229,0 0 0 1px #35463030;
  border-radius:5px;overflow:hidden}
img {display:block;max-height:868px;max-width:690px}
mark {position:absolute;border-radius:6px;background:#ffd45152;box-shadow:0 0 0 3px #bd8516;
  display:flex;align-items:center;justify-content:end;padding-right:12px}
mark b {width:18px;height:18px;background:#175240;border-radius:100%;box-shadow:0 0 0 4px #fff,0 0 0 12px #17524038}
"""

LOGO = """<svg width="50" height="46" viewBox="0 0 50 46" fill="none">
<path d="M25 10Q16 3 3 6V37Q16 34 25 41Q34 34 47 37V6Q34 3 25 10V41" stroke="currentColor"
stroke-width="3.5" stroke-linejoin="round"/><path d="M33 3v21l5-5 5 5V3z" fill="#cb8a19"/></svg>"""


def slide(page, source, language, chapter, tap):
    tag, title, detail = CAPTIONS[language][chapter - 1]
    steps = "".join('<i class="on"></i>' if i <= chapter else "<i></i>" for i in range(1, 8))
    surfaces = {6: ("Mobile browser view", "手机网页视图"), 7: ("Markdown preview", "Markdown 预览")}
    en, zh = surfaces.get(chapter, ("KOReader emulator", "KOReader 模拟器"))
    note = en + " · Sample replies" if language == "en" else zh + " · 示例回答"
    image = base64.b64encode(source.read_bytes()).decode("ascii")
    page.set_content(f"""<!doctype html><html lang="{language}"><meta charset="utf-8">
      <style>{STYLE}</style><main><header>{LOGO}DeepRead</header>
      <section><small><strong>0{chapter}</strong>{escape(tag)}</small>
      <h1>{escape(title)}</h1><p>{escape(detail)}</p></section>
      <footer><nav>{steps}</nav>{note}</footer></main>
      <aside><figure><img src="data:image/png;base64,{image}"></figure></aside></html>""")
    if page.locator("h1").evaluate("e => e.scrollWidth > e.clientWidth"):
        raise ValueError(f"Caption overflow in {source.name}")
    if tap:
        x, y, w, h = tap
        page.locator("figure").evaluate("""(e,coords) => {
          const [left,top,width,height] = coords.map(n => n+'%');
          const tap = document.createElement('mark');
          Object.assign(tap.style, {left,top,width,height, visibility:'hidden'});
          if (coords[2] > 35) tap.append(document.createElement('b'));
          e.append(tap);
        }""", [x/6, y/8, w/6, h/8])


def encode(folder, timing, destination, gif=False):
    parts = "\n".join(f"file {name}.png\nduration {seconds}" for name, seconds in timing)
    listing = folder / "scenes.txt"
    listing.write_text(parts + f"\nfile {timing[-1][0]}.png\n")
    seconds = sum(duration for _, duration in timing)
    options = (["-vf", "fps=2,scale=900:-2:flags=lanczos,split[a][b];"
                "[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none",
                "-loop", "0"] if gif else
               ["-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-threads", "4",
                "-preset", "fast", "-crf", "15", "-movflags", "+faststart"])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", str(listing),
                    *options, "-t", str(seconds), str(destination)], check=True)
    duration = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                    "format=duration", "-of", "csv=p=0", str(destination)]))
    if abs(duration-seconds) > 0.1:
        raise RuntimeError(f"Duration {duration} does not match {seconds}")
    print(destination.name, duration, "seconds,", destination.stat().st_size, "bytes")


def render(page, root, lang, output):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        video, preview = [], []
        for scene, seconds, chapter, tap in SCENES:
            source = (root / "video" / f"{lang}-{scene}.png" if scene in ("phone", "note") else
                      root / "reader" / f"{lang}-package" / f"{scene}.png")
            slide(page, source, lang, chapter, tap)
            page.screenshot(path=folder / f"{scene}.png")
            if tap:
                video.append((scene, seconds-1))
                page.locator("mark").evaluate("e => e.style.visibility='visible'")
                scene += "-tap"
                page.screenshot(path=folder / f"{scene}.png")
                seconds = 1
            video.append((scene, seconds))
            preview.append((scene, 1.5 if chapter in (3, 5) else 2))
        encode(folder, video, output / f"DeepRead-{lang.upper()}.mp4")
        if lang == "en":
            encode(folder, preview, output / "deepread.gif", gif=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as tools:
        browser = tools.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 960}, offline=True)
        for language in CAPTIONS:
            render(page, args.captures, language, args.output)
        browser.close()


if __name__ == "__main__":
    main()
