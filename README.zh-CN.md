# DeepRead 划线深读

**让每一次划线，成为一次知识探索。**

在 KOReader 里划一句话，点「展开讲讲」，就能回到书页继续读。答案到达后，选一个感兴趣的问题接着问，全程可以不打字。每段划线和追问都会存成一篇可编辑的 Markdown 笔记。

[在线试读](https://lionheartlann.github.io/DeepRead/demo/?lang=zh) · [下载](https://github.com/LionheartLann/DeepRead/releases/latest) · [快速开始](#快速开始) · [English](README.md)

[![从划线、后台回答到连续追问和归档的操作演示](docs/images/deepread.gif)](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-ZH.mp4)

[观看 35 秒中文演示](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-ZH.mp4)。画面取自官方 KOReader 模拟器、手机尺寸的浏览器和 Markdown 预览，使用自编书摘和预设回答。

## 一句话能问出什么

海湾两岸合建了一座灯塔。东岸修好公路以后，为什么还愿意出钱维护灯塔？

读到这里，点「展开讲讲」。你可以顺着答案问「这份保险值多少钱」，也可以回到第一轮，换个方向问「能按船次收费吗」。每轮最多提供八个追问。想自己打字时，用手机接着问。回到 Obsidian，原文、回答和手记仍在同一篇笔记里。

## 快速开始

**先试读**　[打开灯塔故事](https://lionheartlann.github.io/DeepRead/demo/?lang=zh)，无需登录、密钥或阅读器。可以点按追问、切换分支、写手记并下载 Markdown。

**读自己的书**　选一台能一直开机的电脑运行服务。主力电脑和 Obsidian 可以随时关闭。没有 KOReader 也可以先用浏览器提问。

1. 下载并解压 [DeepRead-Server.zip](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-Server.zip)。Mac 安装 Python 3.9 以上版本和 curl 后，双击 **Start DeepRead.command**。Linux、Windows 和 NAS 用户参阅 [Docker 指南](docs/setup.md#中文操作指南)。
2. 在「设置」里选择模型、保存并测试。测试使用自编例句，可能消耗额度。回到「书房 → 新划线」，粘贴文字后点「展开讲讲」。
3. 下载 [deepread.koplugin.zip](https://github.com/LionheartLann/DeepRead/releases/latest/download/deepread.koplugin.zip)，解压后将整个文件夹复制到 `koreader/plugins/`。确认 `deepread.koplugin/main.lua` 中间没有多套一层目录，重启 KOReader。
4. 打开[中文示例 EPUB](https://github.com/LionheartLann/DeepRead/releases/latest/download/Two-Shores-ZH.epub)，选中第一句，点「展开讲讲」。输入服务主机的阅读地址和设置页生成的五分钟配对码。手机浏览器打开同一阅读地址，另生成一枚配对码。

Mac 启动脚本默认向局域网开放明文 HTTP 阅读端口 **8766**，只适合可信网络。管理端口 **8765** 保留在本机。Docker 默认两端口都只绑定本机，按指南单独开放阅读端口。

从源码启动时，在项目目录运行以下命令。

```sh
python3 -B -m server.app --open-browser --lan-reader-port 8766
```

## 模型与隐私

| 模型 | 需要准备 |
| --- | --- |
| Ollama | 本机已下载并支持结构化输出的模型 |
| OpenAI 兼容接口 | 支持 Chat Completions 的服务地址、模型 ID 和所需密钥，支持本地推理 |
| OpenRouter | API 密钥，自动筛选标价为零的文字模型，受可用性和额度限制 |
| Codex CLI | 在服务主机上完成登录，Docker 镜像不内置 Codex |

书名、作者、章节、划线及少量前文会发往你的服务器。所选模型还会收到问题和当前分支最近六轮对话。每台配对设备都能查看整个书房。请保护设备缓存、服务凭证和笔记。[问答模块说明](server/问答模块.md) · [安全说明](SECURITY.md)

## 把笔记留在自己手里

默认保存在 `~/.local/share/koreader-deepread/notes/Books`，Docker 内在 `/data/notes/Books`。「展开讲讲」用划线原文命名，「自己提问」用首问命名。长句会截断，重名自动区分。保留隐藏标记，追问才能找到同一篇笔记。

要直接写入 Obsidian，在原生服务主机上选择专用子目录并重启服务。

```sh
python3 -m server.archive --local "$HOME/Documents/Obsidian Vault/DeepRead"
```

- **阅读路径** 支持从旧回答分叉，下载 Markdown 和 Obsidian Canvas，并通过共同词语找到其他书里的相关划线。
- **双语阅读** 可跟随 KOReader 界面或书籍语言，手动选择中文或英文。内置通用、历史、科学、文学模式，可为网页[添加自定义模式](modes/README.md)。
- **原生 Kindle 划线** 可从中英文 My Clippings.txt 中挑选一条，确认后再发送。文件只在浏览器解析。
- **网页选文** 可通过 [Chromium 扩展](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-Extension.zip)打开。解压后以开发者模式加载目录，先在本机 8765 端口运行服务。右键选中文字，点 Open selection in DeepRead。服务离线时，选文可能留在浏览器历史记录里。

[本地归档、私有 GitHub 同步、远程访问与备份](docs/setup.md#中文操作指南)

## 验证范围

已在官方 KOReader macOS 模拟器中走通双语流程，并用 Kindle PW2 v2026.07.1 菜单代码测试 EPUB 和可选中文字的 PDF。浏览器覆盖桌面和手机尺寸，服务端覆盖 macOS、Linux 容器、真实本地模型和协议样例。

实体 Kindle、Kobo、Android、墨水屏刷新、休眠恢复、Windows 主机及不同 NAS 固件仍需要硬件反馈。扫描版 PDF 需要先有可选中的文字层。

[参与贡献](CONTRIBUTING.md) · [复现验收](.cursor/skills/verify-deepread/SKILL.md) · [反馈问题](https://github.com/LionheartLann/DeepRead/issues/new/choose)

公开发行版采用 [AGPL-3.0-only](LICENSE)。DeepRead 是独立项目，需要另外安装 [KOReader](https://github.com/koreader/koreader)。
