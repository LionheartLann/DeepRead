# KOReader SDL walkthrough

Use the [official macOS build](https://github.com/koreader/koreader/wiki/Installation-on-MacOS) for your CPU. From the project root, generate the original sample EPUBs and run both languages with temporary loopback services.

```sh
python3 tools/package.py /tmp/deepread-samples --sample-only
python3 -m verify.reader.emulator /path/to/KOReader.app /tmp/deepread-samples/Two-Shores.epub fixture /tmp/reading-en --language en
python3 -m verify.reader.emulator /path/to/KOReader.app /tmp/deepread-samples/同盟与共同利益-测试.epub fixture /tmp/reading-zh --language zh
```

Use new screenshot directories on each run. Add `--plugin path/to/deepread.koplugin` to test an extracted plugin. Each run opens a clean KOReader profile, selects the first sentence, pairs, returns to the book, waits for a notification, resumes from the top menu and taps two suggestions. The script checks the conversation, parent questions and reading position. The PNG files show native SDL frames. The replies are fixed examples labeled Demo or 演示样例.

To test your own isolated service, replace `fixture` with its URL. Enter a one-time pairing code at the prompt. This creates a device and conversation on that service and may use three paid model calls. Use a test database and archive.

## 中文说明

按上面的命令生成两本自编测试书，在官方 macOS KOReader 中分别复测中英文界面。每次运行需指定新截图目录。默认使用工作区插件，可用 `--plugin` 指向已解压的发行目录。

脚本用临时 KOReader 配置启动原生 SDL 软件渲染器。划线配对后先回到书页，等通知到达，从顶部书本图标继续对话，翻到追问列表末页，连续点选两次追问，再核对父问题与原文位置。使用 `fixture` 时只访问临时本机服务，答案来自固定样例。截图展示模拟器界面，未验证实体 Kindle。

如需接入独立测试服务，请用服务地址替换 `fixture`，按提示输入一次性配对码。该服务会留下测试设备和会话，三次模型调用可能产生费用。请使用独立的测试数据库和归档目录。

Verified with macOS arm64 v2026.07.2-420-g5bf4e1a on both sample books.
