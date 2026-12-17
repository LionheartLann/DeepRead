# Report a security vulnerability

Use [GitHub's private vulnerability report](https://github.com/LionheartLann/DeepRead/security/advisories/new). Include the DeepRead version, installation method, affected device or endpoint, impact, and steps to reproduce with a made-up passage. If the form is unavailable, request a private contact channel in a public issue without disclosing the vulnerability.

Keep credentials, pairing codes, private URLs, logs with personal data, books, and notes out of public issues. Replace any secrets in private reports with placeholders. Rotate exposed API keys at the provider. For a lost device, choose **Settings → Unpair** on the server. Existing device copies of your reading history remain on the device.

## Protect your library

- Keep the admin port on loopback. Use the [network guide](docs/setup.md) before allowing other devices to connect. A paired device can read all conversations and make model calls.
- DeepRead sends the selection, available book metadata, surrounding context, question, and up to six recent turns on the branch to the configured provider. Switching providers can send earlier context to the new provider on your next question. Review the provider's retention policy before using it.
- Protect the data directory, device caches, backups, and exported files. The server stores the admin credential and saved provider key in plaintext. The optional browser extension uses a URL fragment to open your selection locally. Browser history or sync can retain that text, especially if the server is offline.
- A private Git archive includes personal annotations and previous revisions. Deleting a conversation in the library leaves archived notes and exports in place.

## 安全问题反馈

请使用 [GitHub 私密漏洞报告](https://github.com/LionheartLann/DeepRead/security/advisories/new)。说明版本、安装方式、影响范围，并用自编例句提供复现步骤。若表单暂不可用，请在公开 issue 里只询问私下联系方式。

公开反馈请勿附上凭证、配对码、私人网址、含个人信息的日志、书籍或笔记。私密报告也请隐去密钥。若密钥泄露，请在提供方更换。设备遗失后在服务主机的**设置**中**解除配对**，设备已有缓存仍会保留。

管理端口只限本机。每台配对设备都能查看所有会话并调用模型。提问时，模型提供方会收到选段、可用的书籍信息、上下文、问题和当前分支最近最多六轮问答。换模型后，追问可能把旧对话发给新提供方。

妥善保管明文管理凭证、模型密钥、缓存、备份和导出文件。浏览器扩展会把选段放入本机网址片段，浏览器历史或同步记录可能留下副本。Git 私有归档包含手记和历史版本。删除书房会话不会清除归档和导出文件。
