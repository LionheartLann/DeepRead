# Start DeepRead

On a Mac with Python 3.9+ and curl, open **Start DeepRead.command** on a trusted network. Alternatively, open Terminal in this directory and run the following command.

```sh
python3 -B -m server.app --open-browser --lan-reader-port 8766
```

Keep the window open. In **Settings**, choose your model, save it, then test it with the sample passage. The test can use provider credits. **Library → New highlight** works without a reader.

Unzip [deepread.koplugin.zip](https://github.com/LionheartLann/DeepRead/releases/latest/download/deepread.koplugin.zip). Copy the entire `deepread.koplugin` folder into `koreader/plugins/` and restart KOReader. Select text and tap **Explain**. On first use enter the server’s LAN address, such as `http://YOUR-LAN-IP:8766`, and the five-minute code from **Settings → Pair a device**. This port uses plain HTTP. Only use it over a trusted network.

For Docker on Linux, Windows or macOS, run `docker compose up -d --build`. Open <http://127.0.0.1:8765> and enter the value shown by `docker compose exec deepread cat /data/admin.token` privately. Both ports default to localhost. To pair a reader on a trusted LAN, put `DEEPREAD_READER_BIND=0.0.0.0` in a file named `.env` alongside compose.yaml and run the same Compose command again. Keep port 8765 on loopback. Select an HTTP model in Docker. Codex CLI is available in native installs only.

[Setup, backups and troubleshooting](https://github.com/LionheartLann/DeepRead/blob/main/docs/setup.md) · [Source](https://github.com/LionheartLann/DeepRead)

## 中文

在装有 Python 3.9 以上版本和 curl 的 Mac 上，连接可信网络，双击 **Start DeepRead.command**，保持窗口运行。也可以在解压目录打开终端，执行上面的 Python 命令。到设置里选择模型，保存并测试。测试会发送一条自编例句，可能产生费用。在书房里新建划线即可开始。

将插件包解压后的整个 `deepread.koplugin` 文件夹放进 `koreader/plugins/`，重启 KOReader。选中文字，点「展开讲讲」，首次输入服务主机的局域网地址和设置页生成的五分钟配对码。阅读端口 8766 使用明文 HTTP，请仅在可信网络中使用。

Docker 用户运行 `docker compose up -d --build`，在本机浏览器打开 <http://127.0.0.1:8765>，使用 `docker compose exec deepread cat /data/admin.token` 在自己的终端查看管理凭证。请选择 HTTP 模型。若需局域网阅读器连接，按上方说明单独开放 8766。请勿向外开放管理端口 8765。

[中文指南](https://github.com/LionheartLann/DeepRead/blob/main/README.zh-CN.md)
