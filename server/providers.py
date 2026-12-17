"""Server-owned model settings. The browser selects built-ins only."""
from dataclasses import asdict, dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from urllib.parse import urlsplit


NAMES = {"codex": "Codex", "openrouter": "OpenRouter", "openai": "OpenAI-compatible", "ollama": "Ollama"}
OPENROUTER = "server.openrouter_reader:OpenRouterReader"
DEFAULT_URL = {"openai": "https://api.openai.com/v1", "ollama": "http://127.0.0.1:11434"}
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "host.docker.internal")
_write_lock = threading.Lock()


@dataclass(frozen=True)
class Settings:
    provider: str
    base_url: str = ""
    model: str = ""
    api_key: str = field(default="", repr=False)


def _url(value):
    invalid = "Use HTTPS or local HTTP without credentials or query parameters. 请输入 HTTPS 或本机 HTTP 地址，去掉凭据和查询参数。"
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        raise ValueError(invalid) from None
    if (not host or len(value) > 1024 or parsed.username is not None or port == 0
            or not re.fullmatch(r"https?://[A-Za-z0-9.\[\]:_-]+(?:/[A-Za-z0-9._~/-]*)?", value)
            or ".." in parsed.path.split("/") or parsed.netloc.endswith(":")):
        raise ValueError(invalid)
    if host not in LOCAL_HOSTS:
        if parsed.scheme != "https":
            raise ValueError(invalid)
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            if "." not in host or host.endswith((".local", ".internal", ".")):
                raise ValueError(invalid) from None
        else:
            if not address.is_global:
                raise ValueError(invalid)
    return value.rstrip("/")


def _settings(body, previous=None):
    if not isinstance(body, dict) or any(not isinstance(body.get(f, ""), str)
                                        for f in ("provider", "base_url", "model", "api_key")):
        raise ValueError("Invalid provider settings. 模型设置无效。")
    provider = body.get("provider")
    if provider not in NAMES:
        raise ValueError("Select a supported provider. 请选择支持的问答服务。")
    if provider == "codex":
        return Settings(provider)
    url, model = "", ""
    if provider in DEFAULT_URL:
        url = _url(body.get("base_url", "").strip() or DEFAULT_URL[provider])
        model = body.get("model", "").strip()
        if not model or len(model) > 128 or not model.isprintable():
            raise ValueError("Enter a model name. 请输入模型名称。")
    key = body.get("api_key", "").strip()
    if not key and previous and (provider, url) == (previous.provider, previous.base_url):
        key = previous.api_key
    if key and (len(key) > 4096 or not re.fullmatch(r"[!-~]+", key)):
        raise ValueError("Invalid API key. 密钥格式无效。")
    if not key and (provider == "openrouter" or url == DEFAULT_URL["openai"]):
        raise ValueError("Enter your API key. 请输入密钥。")
    return Settings(provider, url, model, key)


def locked():
    return bool(os.environ.get("DEEPREAD_ANSWER_PROVIDER"))


def configuration(data_dir):
    spec = os.environ.get("DEEPREAD_ANSWER_PROVIDER")
    if spec:
        if spec not in DEFAULT_URL:
            return Settings("openrouter" if spec == OPENROUTER else spec)
        key_path = os.environ.get("DEEPREAD_API_KEY_FILE")
        try:
            key = Path(key_path).read_text(encoding="utf-8") if key_path else ""
        except (OSError, ValueError):
            raise ValueError("Cannot read API key file. 无法读取密钥文件。") from None
        return _settings({"provider": spec, "api_key": key, "model": os.environ.get("DEEPREAD_MODEL", ""),
                          "base_url": os.environ.get("DEEPREAD_BASE_URL", "")})
    if data_dir is None:
        return Settings("codex")
    try:
        body = json.loads((Path(data_dir) / "provider.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings("codex")
    except (OSError, ValueError):
        raise ValueError("Cannot read provider.json. 无法读取模型设置。") from None
    return _settings(body)


def save_config(data_dir, body):
    if locked():
        raise ValueError("The server environment controls this provider. 服务端已指定问答模块。")
    path = Path(data_dir) / "provider.json"
    with _write_lock:
        try:
            previous = configuration(data_dir)
        except ValueError:
            previous = None
        settings = _settings(body, previous)
        stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        pending = Path(stream.name)
        try:
            with stream:
                stream.write(json.dumps(asdict(settings)).encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
