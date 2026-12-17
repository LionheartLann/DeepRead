"""Answer a reading question using the local Codex CLI's ChatGPT login."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


SCHEMA = Path(__file__).resolve().with_name("reading_answer.schema.json")
MAX_INPUT_BYTES = 512 * 1024
MAX_OUTPUT_BYTES = 128 * 1024
TIMEOUT_SECONDS = 180
DISABLED_FEATURES = (
    "shell_tool", "unified_exec", "plugins", "apps", "hooks", "computer_use",
    "browser_use", "in_app_browser", "multi_agent", "multi_agent_v2",
    "code_mode", "code_mode_host", "image_generation", "view_image", "skill_search",
)


class CodexReader:
    name = "codex"

    def answer(self, instructions: str, payload: dict) -> dict:
        document = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(document) + len(instructions.encode("utf-8")) > MAX_INPUT_BYTES:
            raise RuntimeError("Shorten the excerpt or conversation. 本次阅读资料过长，请缩短选段或对话后再试。")

        with tempfile.TemporaryDirectory(prefix="deepread-codex-") as directory:
            private = Path(directory)
            workspace = private / "workspace"
            workspace.mkdir()
            prompt = private / "instructions.txt"
            prompt.write_text(instructions, encoding="utf-8")
            response = private / "answer.json"
            command = [
                "codex", "--no-daemon", "--ask-for-approval", "never", "exec",
                "--ignore-user-config", "--ignore-rules", "--ephemeral",
                "--sandbox", "read-only", "--skip-git-repo-check",
                "-c", 'forced_login_method="chatgpt"', "-c", 'web_search="disabled"',
                "-c", "project_doc_max_bytes=0", "--enable", "skip_host_skill_discovery",
                "-c", "model_instructions_file=" + json.dumps(str(prompt)),
                "-c", "sqlite_home=" + json.dumps(str(private / "state")),
                "-c", "log_dir=" + json.dumps(str(private / "log")),
                "--output-schema", str(SCHEMA), "--output-last-message", str(response),
            ]
            for feature in DISABLED_FEATURES:
                command.extend(("--disable", feature))
            command.append("-")

            # Keep the CLI's login location and network environment, but no API keys.
            allowed = (
                "PATH", "HOME", "USER", "TMPDIR", "LANG", "LC_ALL", "CODEX_HOME",
                "CODEX_SANDBOX", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY",
                "https_proxy", "http_proxy", "all_proxy", "no_proxy",
                "SSL_CERT_FILE", "SSL_CERT_DIR",
            )
            env = {key: os.environ[key] for key in allowed if key in os.environ}
            try:
                with tempfile.TemporaryFile(dir=private) as diagnostics:
                    result = subprocess.run(
                        command, input=document, cwd=workspace, env=env,
                        stdout=subprocess.DEVNULL, stderr=diagnostics, timeout=TIMEOUT_SECONDS,
                    )
                    if result.returncode:
                        diagnostics.seek(0, os.SEEK_END)
                        diagnostics.seek(max(0, diagnostics.tell() - 8192))
                        tail = diagnostics.read().lower()
                        if b"unauthorized" in tail or b"not logged in" in tail or b"401 " in tail:
                            raise RuntimeError("Sign in to ChatGPT in Codex on the server. 请在服务端重新登录 ChatGPT。")
                        if b"usage limit" in tail or b"rate limit" in tail or b"429 " in tail:
                            raise RuntimeError("Codex usage limit reached. Codex 使用额度已达上限，请稍后重试。")
                        raise RuntimeError(f"Codex exited with code {result.returncode}. 请检查服务端的登录状态和网络。")
                    # Read only the CLI's startup banner. The transcript below it
                    # may contain quoted text that looks like a model identifier.
                    diagnostics.seek(0)
                    header = diagnostics.read(8192).split(b"--------", 2)
                    match = (re.search(rb"(?m)^model:[ \t]*([a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127})[ \t]*\r?$",
                                       header[1]) if len(header) == 3 else None)
            except FileNotFoundError as exc:
                raise RuntimeError("Codex not found. 请检查服务端的 CLI 安装和 PATH。") from exc
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Codex timed out. Codex 回答超时，请稍后重试。") from exc
            try:
                with response.open("rb") as stream:
                    raw = stream.read(MAX_OUTPUT_BYTES + 1)
                if len(raw) > MAX_OUTPUT_BYTES:
                    raise RuntimeError("Codex response too large. Codex 的回答超过大小上限。")
                answer = json.loads(raw)
            except (OSError, ValueError) as exc:
                raise RuntimeError("Incomplete Codex response. Codex 未返回完整的阅读回答，请重试。") from exc
            if not isinstance(answer, dict):
                raise RuntimeError("Empty Codex response. Codex 未返回可显示的正文，请重试。")
            body = answer.get("answer")
            if not isinstance(body, str) or not body.strip():
                raise RuntimeError("Empty Codex response. Codex 未返回可显示的正文，请重试。")
            options = answer.get("followups")
            if not isinstance(options, list):
                options = []
            return {
                "answer": body.strip(),
                "followups": options,
                "model": match.group(1).decode("ascii") if match else None,
            }
