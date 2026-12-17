# Add a reading mode

A mode tells the model what to look for in a passage. A history mode might ask whose choices mattered. A science mode might vary one condition.

1. Copy [science.json](science.json) to a new file in this directory. Use a short, unique file name such as `ecology.json`. The name must start with a lowercase letter. Use up to 32 lowercase letters, digits, underscores or hyphens. DeepRead reserves `default`.
2. Set `en` and `zh` to the labels readers will see. Keep each label under 65 characters.
3. Write one instruction in each of `prompt.en` and `prompt.zh`. Limit each to 2,000 characters. Keep the existing output format, language and spoiler policy. Review instructions before installing a community template. They are part of the model's system prompt.
4. Run the checks at the project root with `python3 -B -m unittest verify.quality.test_providers_http`.
5. Restart the server. Rebuild the image if you copied the files into Docker. Open a new conversation in the browser and select your mode.

The browser lists installed modes. The KOReader menu lists the bundled modes. Keep the file name stable, because each highlight stores its mode ID. Conversations that refer to a removed template use General.

## 添加阅读模式

复制 [science.json](science.json) 并改名，例如 `ecology.json`。文件名以小写字母开头，最多 32 个字符，只使用小写字母、数字、下划线和连字符。保留 `default` 供通用模式使用。

把菜单名写在 `en` 和 `zh`，各不超过 64 个字符。把指令写在 `prompt.en` 和 `prompt.zh`，各不超过 2,000 个字符。保留回答语言、输出格式和防剧透要求。模板会进入系统提示词，安装社区模板前先阅读内容。

在项目根目录执行 `python3 -B -m unittest verify.quality.test_providers_http`。重启服务后，在网页新对话中选择该模式。若模板打包在 Docker 镜像中，需先重新构建镜像。KOReader 菜单列出内置模式。旧对话会保留模式名，移除模板后使用通用模式。
