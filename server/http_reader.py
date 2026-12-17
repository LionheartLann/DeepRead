"""OpenAI-compatible Chat Completions and Ollama chat adapters."""
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

from .model import ModelError, RetryableModelError
from .providers import LOCAL_HOSTS, NAMES

SCHEMA = json.loads(Path(__file__).with_name("reading_answer.schema.json").read_text())
ANSWER_TIMEOUT = 90
LOCAL_TIMEOUT = 180


def request(url, key, body, timeout):
    # Keep both credentials and reading material off the command line.
    config = 'header = ' + json.dumps("Authorization: Bearer " + key) + "\n" if key else ""
    if body is not None:
        payload = json.dumps(body, ensure_ascii=False)
        config += 'data-binary = ' + json.dumps(payload, ensure_ascii=False) + "\n"
    args = ["/usr/bin/curl", "-q", "--silent", "--globoff", "--config", "-", "--connect-timeout", "12",
            "--max-time", str(timeout), "--max-filesize", "16777216", "--header", "Content-Type: application/json",
            "--user-agent", "KOReader-DeepRead/1", "--write-out", "\n%{http_code}"]
    if urlsplit(url).hostname in LOCAL_HOSTS:
        args.extend(["--noproxy", "*"])
    try:
        result = subprocess.run(args + [url], input=config.encode(), capture_output=True, timeout=timeout + 2)
    except subprocess.TimeoutExpired:
        raise TimeoutError from None
    if result.returncode == 28:
        raise TimeoutError
    if result.returncode:
        raise OSError("Provider connection failed. 模型连接失败。")
    content, _, status = result.stdout.rpartition(b"\n")
    return int(status), content


def read_json(content):
    content = content.strip()
    if content.startswith(("```json\n", "```\n")) and content.endswith("\n```"):
        content = content.split("\n", 1)[1].rsplit("\n", 1)[0]
    return json.loads(content)


class ChatReader:
    def __init__(self, settings):
        self.settings = settings
        self.name = NAMES[settings.provider]
        self.parallel = settings.provider == "openai"
        self.timeout = LOCAL_TIMEOUT if urlsplit(settings.base_url).hostname in LOCAL_HOSTS else ANSWER_TIMEOUT

    def answer(self, instructions, payload):
        ollama = self.settings.provider == "ollama"
        route = "/api/chat" if ollama else "/chat/completions"
        body = {"model": self.settings.model, "stream": False,
                "messages": [{"role": "system", "content": instructions},
                             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}
        if ollama:
            body["format"] = SCHEMA
        else:
            body["response_format"] = {"type": "json_object"}
        try:
            status, raw = request(self.settings.base_url + route, self.settings.api_key, body, self.timeout)
        except (OSError, ValueError):
            raise RetryableModelError("Could not reach the model. 请检查模型地址和连接。") from None
        if status != 200:
            message = f"{self.name} HTTP {status}. Check the model, endpoint and key. 请检查模型、地址和密钥。"
            if status in (408, 425, 429) or 500 <= status < 600:
                raise RetryableModelError(message)
            raise ModelError(message)
        try:
            reply = json.loads(raw)
            if ollama:
                if reply.get("done") is not True or reply.get("done_reason", "stop") != "stop":
                    raise ValueError
                message = reply["message"]
            else:
                choice = reply["choices"][0]
                if choice.get("finish_reason") != "stop":
                    raise ValueError
                message = choice["message"]
            answer = read_json(message["content"])
            if not isinstance(answer["answer"], str) or not answer["answer"].strip():
                raise ValueError
            return {"answer": answer["answer"], "followups": answer.get("followups"), "model": reply.get("model")}
        except (AttributeError, TypeError, ValueError, IndexError, KeyError):
            raise RetryableModelError("Incomplete model response. 模型未返回完整回答。") from None
