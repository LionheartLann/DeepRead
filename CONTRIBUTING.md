# Contribute to DeepRead

A report from an actual reader is especially useful. Use [the device form](https://github.com/LionheartLann/DeepRead/issues/new/choose) with a public sample EPUB. Share your model of reader, KOReader build, which steps worked and the first step that failed. Remove private passages and credentials from screenshots.

## Local checks

From a clean checkout run these commands. They use temporary data and fixture providers.

```sh
python3 -B -m unittest discover -s verify/quality
python3 -B -m unittest discover -s verify/store
python3 -B tools/package.py dist
```

Use the [verification skill](.cursor/skills/verify-deepread/SKILL.md) for a complete run. Pass the official reader ZIP and LuaJIT to exercise the [plugin](verify/reader/README.md). For the native reader, use the [SDL driver](verify/reader/emulator.md). A model test through `verify.quality.live` calls your provider three times and can consume credits.

## Changes readers can try

- Add a [reading mode](modes/README.md) with one original sample passage. Include the actual questions you would ask next.
- Add a small failing test before fixing a lost or duplicated question. Show the stored conversation and the visible outcome.
- For a translation, include a narrow-screen capture. For a provider, demonstrate that credentials stay on the server.
- Keep each pull request focused. Describe who the change helps, how you tested it and what remains unverified. Never submit a real vault, book, token or device configuration. Contributions to the public distribution use its [license](LICENSE).

## Reproduce the walkthrough

Use the English and Chinese SDL fixture commands and place their output in `captures/reader/en-package` and `captures/reader/zh-package`. For the paired phone and rendered note, install Python Playwright with Chrome and Chromium, markdown-it-py, FFmpeg with libx264 and ffprobe. Run these commands and check every frame for private information before sharing.

```sh
python3 -B -m verify.web.capture captures/video
python3 -B tools/walkthrough.py captures videos
```

## 中文

欢迎用示例书反馈 Kindle、Kobo、Android 等设备的兼容性，注明设备型号、KOReader 版本、成功步骤和首次出错的位置。请勿上传真实书摘、设备配置或凭证。提交阅读模式时，附上自编选段和你希望追问的问题。修改插件或服务后，运行上方测试并注明未验证的环节。
