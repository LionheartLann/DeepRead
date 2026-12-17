# KOReader interaction tests

Run from the repository root with LuaJIT or Lua 5.1 and the [KOReader release zip](https://github.com/koreader/koreader/releases/tag/v2026.07.1).

```sh
python3 -m verify.reader.run --lua luajit --archive ../koreader-kindlepw2-v2026.07.1.zip
```

Pass `--plugin path/to/deepread.koplugin` to test an extracted distribution. By default the driver loads the working tree. It reads the highlight menu methods from the supplied KOReader archive and drives the plugin against a temporary HTTP server and SQLite database. No API key or existing DeepRead service is needed.

Each EPUB and PDF scenario runs in English and Simplified Chinese. The driver pairs a device, starts a conversation, asks two suggested questions, loses a response, reconnects and verifies that the server generated each answer once. It restores the conversation offline, queues a rephrasing request, verifies history and sends a custom first question in a second conversation. It also checks language fallback and mode persistence.

Rendering, LuaSocket and device storage use adapters here. See [the SDL walkthrough](emulator.md) to exercise the native menus, document engine and sockets. Physical device behavior still requires hardware.

## 中文说明

在项目根目录运行上面的命令，使用 LuaJIT 或 Lua 5.1 和官方 KOReader 安装包。可加 `--plugin 解压目录/deepread.koplugin` 验证发布包，默认读取工作区。脚本通过临时回环 HTTP 服务生成配对码，使用独立数据库和固定答复，无需模型密钥。

EPUB 和 PDF 分别以中英文界面执行。测试覆盖配对、首答、两次点选追问、丢失回复后的去重、离线恢复、「换个讲法」补发、历史列表和第二个会话的自定义首问。另检查书籍语言回退及阅读模式持久化。完成配对后，从首答到两次追问都无需键盘。

此测试替代了窗口绘制、设备存储及 LuaSocket。[SDL 复测](emulator.md) 覆盖原生菜单、排版和网络。真机触控、墨水屏、无线网络和休眠仍需在对应设备验证。
