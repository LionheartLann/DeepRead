"""Build the KOReader plugin and its small, self-authored EPUB for acceptance testing."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo
import argparse
import hashlib
import json
import re


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin" / "deepread.koplugin"
LUA = ("_meta.lua", "main.lua", "deepread_cache.lua", "deepread_i18n.lua", "deepread_net.lua")
SERVER = (
    "LICENSE", "NOTICE", "START.md", "Start DeepRead.command", "Dockerfile", ".dockerignore", "compose.yaml",
    "server/app.py", "server/store.py", "server/model.py", "server/providers.py", "server/codex_reader.py",
    "server/http_reader.py", "server/openrouter_reader.py", "server/archive.py", "server/archive_git.py",
    "server/trails.py", "server/reading_answer.schema.json", "server/问答模块.md", "modes/README.md",
    "modes/history.json", "modes/literature.json", "modes/science.json",
    "web/index.html", "web/app.js", "web/style.css", "web/library.js",
)
EXTENSION = ("extension/manifest.json", "extension/selection.js", "LICENSE", "NOTICE")


def read(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Expected a regular source file at {path}")
    return path.read_bytes()



def archive(destination, entries):
    with NamedTemporaryFile(dir=destination.parent, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with ZipFile(path, "w") as out:
            for name, data in entries:
                info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16
                info.compress_type = ZIP_STORED if name == "mimetype" else ZIP_DEFLATED
                out.writestr(info, data)
        path.chmod(0o644)
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)


def sample_epub(english=False):
    if english:
        pages = sample_epub()
        for key in ("EPUB/book.opf", "EPUB/nav.xhtml", "EPUB/text.xhtml"):
            page = pages[key].replace("zh-CN", "en").replace("划线深读测试书房", "DeepRead")
            page = page.replace("同盟与共同利益", "Two Shores").replace("共同防务", "The lighthouse")
            page = page.replace("目录", "Contents").replace("1d72ca4c-6817-4f7d-9fcc-a631cd991b5a", "53bb5242-7e53-4edc-b875-2d382431738b")
            if key == "EPUB/text.xhtml":
                page = page.split("</h1>")[0] + """</h1><p>The treaty stood, but the will to act together changed.</p>
<p>Two towns shared a lighthouse. At first, ships from both shores passed it every day. Then the eastern town built a road. Its merchants traded their boats for carts. Across the bay, the western town still sent every shipment by sea.</p>
<p>The lamp needed just as much oil as before. At the next meeting, the two keepers brought very different ideas about who should pay for it.</p></body></html>"""
            pages[key] = page
        return pages
    return {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": """<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="EPUB/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>""",
        "EPUB/book.opf": """<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:1d72ca4c-6817-4f7d-9fcc-a631cd991b5a</dc:identifier>
<dc:title>同盟与共同利益</dc:title><dc:creator>划线深读测试书房</dc:creator><dc:language>zh-CN</dc:language>
<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>
<manifest><item id="text" href="text.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="text"/></spine></package>""",
        "EPUB/nav.xhtml": """<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="zh-CN"><head><title>目录</title></head><body>
<nav epub:type="toc"><ol><li><a href="text.xhtml#alliance">共同防务</a></li></ol></nav></body></html>""",
        "EPUB/text.xhtml": """<html xmlns="http://www.w3.org/1999/xhtml" lang="zh-CN"><head><title>共同防务</title></head>
<body><h1 id="alliance">共同防务</h1><p>条约仍在，共同行动的意愿却会改变。</p>
<p>海湾两岸的居民合建了一座灯塔。起初，两边的商船都每天经过这里。几年后，东岸多了一条陆路，西岸仍靠海运。灯塔依然有用，两边却需要重新商量，各出多少人手维护它。</p>
<p>当初约定的费用，与后来愿意多出的一份力，是两件可以分开讨论的事。</p></body></html>""",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--sample-only", action="store_true")
    parser.add_argument("--tag", help="Require a matching plugin and extension release tag")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    archive(args.output_dir / "Two-Shores.epub", sample_epub(True).items())
    archive(args.output_dir / ("同盟与共同利益-测试.epub" if args.sample_only else "Two-Shores-ZH.epub"), sample_epub().items())
    if args.sample_only:
        return
    version = re.search(r'version = "([0-9.]+)"', read(PLUGIN / "_meta.lua").decode()).group(1)
    if args.tag and args.tag != "v" + version:
        parser.error("Tag differs from _meta.lua")
    if version != json.loads(read(ROOT / EXTENSION[0]))["version"]:
        parser.error("Extension version differs from plugin")
    entries = [(f"{PLUGIN.name}/{name}", read(PLUGIN / name)) for name in LUA]
    entries.extend((f"{PLUGIN.name}/{name}", read(ROOT / name)) for name in ("LICENSE", "NOTICE"))
    archive(args.output_dir / "deepread.koplugin.zip", entries)
    archive(args.output_dir / "DeepRead-Server.zip", [
        ("DeepRead/" + name, read(ROOT / name)) for name in SERVER])
    archive(args.output_dir / "DeepRead-Extension.zip", [
        ("DeepRead-Extension/" + Path(name).name, read(ROOT / name)) for name in EXTENSION])
    assets = ("deepread.koplugin.zip", "DeepRead-Server.zip", "DeepRead-Extension.zip",
              "Two-Shores.epub", "Two-Shores-ZH.epub")
    lines = [hashlib.sha256(read(args.output_dir.resolve() / name)).hexdigest() + "  " + name
             for name in assets]
    (args.output_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
