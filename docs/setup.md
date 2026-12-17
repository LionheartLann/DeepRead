# Run DeepRead on your own server

[中文操作指南](#中文操作指南) · [First question](../START.md) · [Security](../SECURITY.md)

Keep one server awake while you read. Your other computers can sleep. Each paired device can read the whole library and ask questions on your account.

## Start a native server

On macOS or Linux, use Python 3.9 or later and `/usr/bin/curl`. Open a terminal in the extracted server folder. For browser access on this machine alone, run the first command. For a reader or phone on trusted Wi-Fi, use the second command instead.

```sh
python3 -B -m server.app --open-browser
```

```sh
python3 -B -m server.app --open-browser --lan-reader-port 8766
```

On a Mac, **Start DeepRead.command** runs the second command. Keep the terminal open. The browser signs in once through a link that expires after 90 seconds. If it expires, open <http://127.0.0.1:8765> and enter the contents of `admin.token` privately. The default data directory is `~/.local/share/koreader-deepread/`. On a headless host, omit `--open-browser` and use an SSH tunnel.

## Use Docker Compose

Use Linux containers with Docker Compose on Linux, Windows, macOS, or a compatible NAS. On Synology, use a Container Manager project that supports Compose builds, or run Compose over SSH. Keep the extracted folder intact. The build uses files next to `compose.yaml`. These instructions describe the configuration. Hardware and NAS firmware vary.

1. Run `docker compose up -d --build` in the server folder. Check `docker compose ps` for a healthy service.
2. In a private terminal, run `docker compose exec deepread cat /data/admin.token`. Enter the value at <http://127.0.0.1:8765> on the host.
3. For a remote host, forward the admin port to your computer with `ssh -N -L 8765:127.0.0.1:8765 user@server`. Replace `user@server` with your SSH login. Leave the tunnel open while you use the local address.
4. To pair LAN devices, set `DEEPREAD_READER_BIND` in `.env` next to `compose.yaml` to the host's LAN IPv4 address. Run `docker compose up -d` again. Allow TCP 8766 only from trusted devices. On an internet-facing server, keep both ports on loopback and use a private network or the [HTTPS reader setup](#reach-koreader-over-https) on a native install.

Both published ports default to loopback. Keep the admin port there. Docker documents [port exposure and limitations for engines before 28.0.0](https://docs.docker.com/engine/network/port-publishing/). The container runs as UID 10001. Its Compose volume `library` holds `/data`. Keep the same Compose project name across upgrades to reuse the volume.

## Test the model and pair a reader

1. Open **Settings → Answer model** as the server owner. Choose a provider and save the settings. Wait for pending questions and retries to finish before switching models.
2. Choose **Test saved model**. The server sends a sample passage to the provider and shows the model name on success. The test can consume credit. It creates no library entry.
3. Copy the unzipped `deepread.koplugin` directory into `koreader/plugins/`. Restart KOReader. Select text in an EPUB or a PDF with selectable text. Tap **Explain → Pair and ask**.
4. On the host, choose **Settings → Pair a device → Create pairing code**. Enter the host's reader address, such as `http://YOUR-LAN-IP:8766`, and the eight-digit code on the reader. Replace `YOUR-LAN-IP` with the server's address. The code works once for five minutes. Generating another code cancels the previous one.
5. For a phone, open the same reader address and enter a fresh code. For a lost device, use **Settings → Unpair**. Revocation blocks future requests. Copies already on the device remain there.

The LAN port uses plain HTTP. Anyone who can intercept traffic could read excerpts or credentials. Use it only on a trusted network. Avoid router port forwarding.

| Provider | What to enter |
| --- | --- |
| OpenRouter | An API key. DeepRead selects models listed at zero price. Provider limits still apply. |
| OpenAI-compatible | A Chat Completions base URL such as `https://api.openai.com/v1`, a model ID with JSON output, and a key if required. |
| Ollama | An installed model name and the base URL, normally `http://127.0.0.1:11434`. Inside Docker, use `http://host.docker.internal:11434` only if the host service accepts connections from the container. |
| Codex CLI | Sign in on the native server under the service account. The Docker image omits the CLI. |

Remote HTTP model endpoints require HTTPS. The server stores browser-supplied keys in plaintext in `provider.json` with mode `0600`. Leave the key blank to reuse it for the same provider and endpoint. Keep backups private. Setting `DEEPREAD_ANSWER_PROVIDER` in the server environment locks provider selection.

## Save notes in Obsidian

The server writes one Markdown file per conversation under `notes/Books/` in its data directory. **Explain** uses the passage for the filename. A custom first question uses the question. DeepRead shortens long names and numbers duplicates. Write under **My notes**. Keep the hidden HTML comments, book folder, and `.md` extension so follow-ups reach the same note.

For a native server, stop DeepRead and choose a dedicated folder in your vault. Restart with the same data directory. If you set `--data-dir`, pass it to both commands. The environment variable `DEEPREAD_NOTES_DIR` overrides the saved archive configuration.

```sh
python3 -B -m server.archive --local "$HOME/Documents/Obsidian Vault/DeepRead"
```

On Docker, copy a snapshot with `docker compose cp deepread:/data/notes ./DeepRead-notes` into a new destination. To keep notes accessible on the host, mount a dedicated host directory at `/data/notes`. Copy existing notes there first and grant UID 10001 write access. Leave the `library` volume at `/data`.

For another computer, share only the dedicated notes folder through [Syncthing](https://docs.syncthing.net/intro/getting-started.html). Wait for edits to sync before changing the same file elsewhere. Choose one sync method per folder. For a separate export, open **Reading trail** in the browser and download Markdown or Obsidian Canvas. The export contains the conversation. Handwritten notes remain in the archive.

## Sync through a private GitHub repository

This optional native setup sends the entire managed note, including **My notes**, to GitHub. Use a dedicated private repository with one `origin` and matching fetch and push URLs. Install Git and GitHub CLI under the service account. Replace `OWNER/PRIVATE-NOTES` with your notes repository. Verify that the result is `PRIVATE` before continuing.

```sh
notes_repo="OWNER/PRIVATE-NOTES"
notes_dir="$HOME/Documents/Obsidian Vault/DeepRead"
gh auth status
gh repo view "$notes_repo" --json visibility --jq '.visibility'
```

Stop the native server. Clone into a new directory, or skip the clone if you already have that checkout. Run the archive command in the DeepRead server folder. It can sync existing changes immediately.

```sh
gh repo clone "$notes_repo" "$notes_dir"
python3 -B -m server.archive "$notes_dir"
```

Restart DeepRead. It checks for changes about every 45 seconds and verifies repository privacy before transfers. On a second computer, clone the same branch into your vault. For a read-only copy, run `git -C "$notes_dir" pull --ff-only`. To sync edits with the same safeguards, run this command from the matching DeepRead server folder on that computer.

```sh
python3 -B -c 'import sys; from pathlib import Path; from server.archive_git import sync; sync(Path(sys.argv[1]))' "$notes_dir"
```

Keep only one archive writer connected to the conversation database. If histories diverge, preserve both copies and resolve the conflict before resuming sync.

## Reach KOReader over HTTPS

Use a private connection where available. [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel) makes its HTTPS endpoint public on the internet. If you choose that exposure, stop the native server and restart it with a separate reader API on loopback.

```sh
python3 -B -m server.app --public-reader-port 18765
```

Forward only `http://127.0.0.1:18765`. This API accepts pairing and authenticated reading requests. It has no browser UI or admin routes. Use a dedicated HTTPS endpoint with a trusted certificate. For a configured Tailscale host, check the [Funnel CLI instructions](https://tailscale.com/docs/reference/tailscale-cli/funnel) and existing routes before enabling port 443.

```sh
tailscale funnel status
tailscale funnel --bg --https=443 http://127.0.0.1:18765
```

Enter the HTTPS origin in KOReader, without a path or trailing slash. Use the local admin page to generate a code. To disable this route, run `tailscale funnel --https=443 http://127.0.0.1:18765 off`. Never forward 8765. The native LAN and public reader flags are mutually exclusive.

## Back up, upgrade, or roll back

1. Send queued questions before changing the reader address. Wait for answers, sync handwritten edits, and check **Settings → Markdown archive**. Stop the native service with Control+C or run `docker compose stop`.
2. Copy the **whole** data directory, external notes including any `.git` directory, and current server and plugin files into a private backup. For stopped containers, use `docker compose cp deepread:/data ./DeepRead-backup` with a new destination. Keep volume backups separate from the installation. Avoid commands that remove [Docker volumes](https://docs.docker.com/engine/storage/volumes/).
3. Install the matching server and plugin. Start one server against the same data. Local archives migrate legacy 64-character hash names at startup. Git archives wait for a successful sync. Check filenames, hidden markers, answers, and personal notes before syncing other computers. Update links that used old filenames.
4. To roll back, stop the new server. Preserve changes made since the backup. Restore the old code, plugin, data directory, and notes together in a separate location or volume. Keep Git sync disconnected until you reconcile remote changes. Verify the restored library before switching devices back.

## Troubleshoot a connection

| Symptom | Check |
| --- | --- |
| Missing **Explain** | Verify `koreader/plugins/deepread.koplugin/main.lua`. Restart KOReader and select text in a book. |
| Pairing fails | Check the server is awake, its current LAN address, the reader port, firewall, and guest Wi-Fi isolation. Generate a new code. After pairing, use **Test connection** in KOReader. |
| Admin page unavailable | On the server, run `curl -fsS http://127.0.0.1:8765/healthz`. A healthy listener returns `{"ok": true}`. Test the model separately. |
| Missing notes | Check **Markdown archive** for the active path, write permissions, or a sync error. Deleting a conversation leaves its archived Markdown intact. |

## 中文操作指南

只需让运行 DeepRead 的主机保持唤醒。其他电脑可以关机。每台配对设备都能读取整个书房，并使用你的模型额度。

### 启动和连接

- macOS 和 Linux 需要 Python 3.9 以上版本及 `/usr/bin/curl`。Mac 用户可在可信网络双击 **Start DeepRead.command** 并保留终端窗口。只在本机使用时运行 `python3 -B -m server.app --open-browser`。需要手机或阅读器时加上 `--lan-reader-port 8766`。
- Linux、Windows 或支持 Compose 的 NAS 可按 [Docker 步骤](#use-docker-compose)启动 Linux 容器。群晖需要能构建本地镜像的 Container Manager 项目，或通过 SSH 运行 Compose。两个端口默认都只限本机。在 `.env` 中将 `DEEPREAD_READER_BIND` 设为主机局域网 IPv4 地址，重新运行 `docker compose up -d`，只允许可信设备访问 8766。
- 主机浏览器打开 <http://127.0.0.1:8765>。原生服务自动登录链接只用一次，90 秒过期。过期后使用数据目录内的 `admin.token`。容器用户可在自己的终端执行 `docker compose exec deepread cat /data/admin.token`。远程管理使用 SSH 隧道。切勿公开 8765。
- 进入**设置 → 问答模型**，选择提供方并保存，点击**测试已保存的模型**。测试发送灯塔例句，可能消耗额度，不写入书房。详见[模型接入说明](../server/问答模块.md)。容器内请选择 HTTP 模型。本机配置的密钥以明文保存在权限为 `0600` 的 `provider.json`。等待所有排队、重试和运行中的提问结束后再更换模型。
- 把 `deepread.koplugin` 整个目录复制到 `koreader/plugins/`，重启 KOReader。选中可复制的正文，点**展开讲讲 → 配对并提问**。在主机设置页生成八位配对码，阅读器输入主机局域网阅读地址和配对码。配对码五分钟内限用一次，新码会替换旧码。手机打开同一个阅读地址，另取一个码。HTTP 是明文连接，只能在可信网络使用。
- 若无法连接，检查主机是否唤醒、地址是否改变、防火墙和访客网络隔离。配对后可点**测试深读连接**。设备遗失时在主机设置页**解除配对**。撤销授权无法清除设备上已有的副本。

### 归档与远程访问

默认笔记在数据目录的 `notes/Books/`。普通划线以原文命名，自定义首问以问题命名。长标题会截短，重名自动编号。请在**我的笔记**下写手记，保留书籍目录、文件扩展名和隐藏注释。浏览器的**阅读路径**可单独导出 Markdown 和 Obsidian Canvas。手记保存在原始归档中。

原生服务停机后，按[本地归档步骤](#save-notes-in-obsidian)设置 Obsidian 专用子目录，再用原数据目录启动。若设置了 `DEEPREAD_NOTES_DIR`，它会覆盖归档配置。容器可将专用目录挂到 `/data/notes`，先复制原有笔记，再给 UID 10001 写权限。可用 Syncthing 同步专用笔记目录。不要同步数据库或密钥。

若使用 [GitHub 私有同步](#sync-through-a-private-github-repository)，确认仓库可见性为 `PRIVATE`。整个归档文件连同手记都会上传。用服务账号安装 Git、登录 `gh`，克隆专用仓库后停服设置。重启后约每 45 秒检查一次。其他电脑可拉取同一分支。出现冲突时保留两边内容，先合并再继续。不要同时让两种同步工具写同一个目录。

外网阅读优先使用私有网络。若接受公开 HTTPS 入口，可参考 [Tailscale Funnel 步骤](#reach-koreader-over-https)。只转发绑定本机回环地址的阅读接口 18765。该接口只供 KOReader 配对和读书，不提供网页。更换地址前先点**发送待发提问**并确认送达。

### 升级和回滚

等问答结束、同步手记后停服。备份默认目录 `~/.local/share/koreader-deepread/` 或自定义数据目录、外部笔记含 `.git`、服务代码及插件。容器用 `docker compose stop` 停服，再用 `docker compose cp deepread:/data ./DeepRead-backup` 复制到新目录。升级时保持 Compose 项目名一致以沿用原数据卷。

同一数据库只启动一个服务。旧版 64 位哈希笔记会在本地归档启动时或 Git 首次成功同步时改名。核对回答、隐藏标记和手记后再同步其他电脑。回滚时先保存升级后的改动，在独立目录或数据卷恢复配套的旧代码、插件、完整数据和笔记。核对远端变化前暂停 Git 同步。
