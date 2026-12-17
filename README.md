# DeepRead

**Turn every highlight into a conversation.**

An open-source AI reading companion for KOReader. Tap a passage, keep reading while the answer arrives, then explore a question without typing. Keep the whole conversation as an editable Markdown note in Obsidian.

[Try the interactive demo](https://lionheartlann.github.io/DeepRead/demo/) · [Download](https://github.com/LionheartLann/DeepRead/releases/latest) · [Quick start](#quick-start) · [简体中文](README.zh-CN.md)

[![KOReader walkthrough showing a highlight, a background answer, suggested questions and a Markdown note](docs/images/deepread.gif)](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-EN.mp4)

[Watch the 35-second walkthrough](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-EN.mp4). The video uses native KOReader emulator frames, a mobile browser viewport and a rendered Markdown note. The demo and video use scripted answers.

## A question you might not think to ask

Two towns share a lighthouse. Then one builds a road. Who still has a reason to pay for the lamp?

1. Highlight a sentence and tap **Explain**. Return to the book while your server works.
2. Open the answer and tap a suggested question such as *Why would the east still contribute?* Each answer can offer up to eight directions.
3. Follow the insurance argument or go back and ask who should pay. The reading trail keeps both branches. Continue on your phone when you want a keyboard.
4. Open the note in Obsidian. New replies join the same file. Your own observations stay under **My notes**.

## Quick start

**Just curious?** [Try the lighthouse story](https://lionheartlann.github.io/DeepRead/demo/) in a browser. No account, reader or API key is required. You can take different paths, write a note and download the Markdown.

**For your own passages**, choose an always-on computer, a model and a trusted network. Start with the browser if you do not have KOReader yet.

| Step | What to do |
| --- | --- |
| 1. Start the server | Extract [DeepRead-Server.zip](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-Server.zip). On a Mac with Python 3.9+ and curl, open **Start DeepRead.command**. On Linux, Windows or a NAS, follow [the Docker steps](docs/setup.md#use-docker-compose). |
| 2. Ask once | In **Settings**, choose a provider, save and test it. A test sends a sample and may use credits. Open **Library → New highlight**, paste a sentence and choose **Explain this**. |
| 3. Install the plugin | Unzip [deepread.koplugin.zip](https://github.com/LionheartLann/DeepRead/releases/latest/download/deepread.koplugin.zip). Copy the complete folder to `koreader/plugins/deepread.koplugin/` so `main.lua` sits directly inside. Restart KOReader. |
| 4. Pair | Open [Two Shores.epub](https://github.com/LionheartLann/DeepRead/releases/latest/download/Two-Shores.epub), select the first sentence and tap **Explain**. Enter the **reader address** shown in Settings and a fresh five-minute pairing code. Use a second code for a phone. |

On a trusted network the Mac launcher opens the reader port **8766** over plain HTTP. Keep the admin page on **127.0.0.1:8765**. Docker binds both ports to localhost until you [enable LAN access](docs/setup.md). The computer running DeepRead needs to stay awake. Obsidian and your other computers can be offline.

From source on macOS or Linux, run the following from the project directory.

```sh
python3 -B -m server.app --open-browser --lan-reader-port 8766
```

[Installation and backups](docs/setup.md) · [Model setup](START.md) · [Security](SECURITY.md) · [Releases](CHANGELOG.md)

## Choose what leaves your device

| Provider | What you need |
| --- | --- |
| Ollama | A running Ollama server and a downloaded model that handles structured output |
| OpenAI-compatible | A Chat Completions base URL, model ID and a key if required. Local servers work too. |
| OpenRouter | Your API key. DeepRead filters for zero-price text models. Availability and quotas vary. |
| Codex CLI | A native installation signed in on the server. The Docker image does not bundle Codex. |

The plugin sends the passage, book details and nearby context to your server. The selected model receives that material, your question and up to six recent turns from the current branch. Every paired device can access your library. Server credentials, device caches and Markdown are sensitive. [Read the data flow](SECURITY.md) before pairing.

**Notes work locally by default.** Look under `~/.local/share/koreader-deepread/notes/Books` or `/data/notes/Books` in Docker. Explain uses the passage as the filename. Ask DeepRead uses your first question. Filenames are shortened and disambiguated. Leave the hidden comments intact so a follow-up can find the file. To write into an existing Obsidian vault, choose a dedicated subfolder and restart the native server.

```sh
python3 -m server.archive --local "$HOME/Documents/Obsidian Vault/DeepRead"
```

Optional private GitHub sync, Syncthing and HTTPS are covered in [the setup guide](docs/setup.md).

## Explore your library

- **Reading trails** let you jump to an earlier question, reply there and download the tree as Markdown or an Obsidian Canvas. Shared words suggest passages in other books locally.
- **Languages and modes** include English and Simplified Chinese. The plugin can follow KOReader or the book language. Try History, Science or Literature, or [add a browser mode](modes/README.md).
- **Native Kindle highlights** can be imported from an English or Chinese My Clippings.txt file. Choose one entry in the browser and review it before sending.
- **Browser selections** can be opened with the optional [Chromium extension](https://github.com/LionheartLann/DeepRead/releases/latest/download/DeepRead-Extension.zip). Extract and load the folder as an unpacked extension. Start DeepRead on localhost port 8765 first. Right-click selected text and choose **Open selection in DeepRead**. The URL fragment can appear in browser history if your server is offline.

## Compatibility and verification

| Surface | Coverage |
| --- | --- |
| KOReader | Kindle PW2 v2026.07.1 menu code with EPUB and selectable PDF callbacks. Native macOS SDL walkthrough in English and Chinese. |
| Browser | Desktop Chrome and phone-sized Chrome viewports. |
| Server | Native macOS, Linux container, SQLite restart, real local OpenAI-compatible inference and isolated protocol tests. |
| Still needs hardware reports | Physical Kindle, Kobo and Android devices, e-ink refresh, suspend/resume, Windows hosts and NAS firmware. Scanned pages need selectable text. |

[Contribute a device report or reading mode](CONTRIBUTING.md) · [Repeat the verification](.cursor/skills/verify-deepread/SKILL.md) · [Report a problem](https://github.com/LionheartLann/DeepRead/issues/new/choose)

## License

The public distribution is licensed under [AGPL-3.0-only](LICENSE). DeepRead is an independent project. [KOReader](https://github.com/koreader/koreader) is installed separately.
