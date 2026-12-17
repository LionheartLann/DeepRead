"""DeepRead answer provider using ranked, zero-price OpenRouter text models."""
import json
import os
import threading
import time
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .http_reader import request, read_json, SCHEMA
from .model import RetryableModelError

ANSWER_TIMEOUT = 90
API = "https://openrouter.ai/api/v1"
CATALOG = "/models?sort=intelligence-high-to-low&output_modalities=text"
PRICE_CAP = {"prompt": 0, "completion": 0, "request": 0}


def free_candidates(rows):
    """Keep the intelligence ranking of named, zero-price text generators."""
    result = []
    for row in rows:
        model = row.get("id", "")
        price = row.get("pricing") or {}
        arch = row.get("architecture") or {}
        params = set(row.get("supported_parameters") or [])
        if (not model or model.startswith(("~", "openrouter/")) or model.endswith(":batch")
                or (params and params <= {"tool_choice", "tools"})
                or "text" not in arch.get("input_modalities", [])
                or arch.get("output_modalities") != ["text"]
                or "prompt" not in price or "completion" not in price):
            continue
        try:
            if any(Decimal(str(value)) != 0 for value in price.values()):
                continue
        except InvalidOperation:
            continue
        result.append(row)
    return result


class ModelUnavailable(RetryableModelError):
    """Another eligible free model may still be available."""


def read_answer(reply, model_requested):
    try:
        model = reply["model"]
        if not isinstance(model, str) or not model.strip() or model == "openrouter/free":
            raise ValueError("missing serving model")
        if model_requested != "openrouter/free" and model.removesuffix(":free") != model_requested.removesuffix(":free"):
            raise ValueError("unexpected model")
        choice = reply["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError("incomplete answer")
        result = read_json(choice["message"]["content"])
        answer, questions = result["answer"], result["followups"]
        if not isinstance(answer, str) or not answer.strip() or not isinstance(questions, list):
            raise ValueError("missing answer")
        if len(questions) != 8 or not all(isinstance(q, str) and 0 < len(q.strip()) <= 120 for q in questions):
            raise ValueError("invalid questions")
        if len({q.strip() for q in questions}) != 8:
            raise ValueError("duplicate questions")
    except (IndexError, KeyError, AttributeError, ValueError, TypeError):
        raise ModelUnavailable("Invalid answer or follow-ups. 免费模型未返回完整的正文和八个不同的追问。") from None
    return {"answer": answer, "followups": questions, "model": model}


def _http(route, key, body):
    return request(API + route, key, body, ANSWER_TIMEOUT if body else 20)


class OpenRouterReader:
    name = "OpenRouter"
    parallel = True

    def __init__(self, api_key=""):
        self.api_key = api_key
        self.rows = []
        self.expires = 0
        self.busy_until = {}
        self.in_flight = Counter()
        self.catalog_lock = threading.Lock()
        self.routing_lock = threading.Lock()

    def request(self, route, key, body=None):
        try:
            status, raw = _http(route, key, body)
            if status == 200:
                return json.loads(raw)
        except (OSError, ValueError):
            if body:
                raise ModelUnavailable("Model timed out or returned invalid data. 模型超时或未返回有效响应。") from None
            raise RetryableModelError("Invalid OpenRouter model catalog. 未收到有效模型目录。") from None

        reason = raw[:16384].decode("utf-8", errors="replace").lower()
        if status == 404 and any(term in reason for term in ("zdr violation", "data policy", "guardrail")):
            raise RuntimeError("OpenRouter HTTP 404. Check data policies and Guardrails. 账号的数据保留或 Guardrail 设置排除了当前免费端点。")
        quota = any(term in reason for term in ("daily", "per-day", "quota"))
        if body and (status in (404, 408, 502, 503, 504) or
                     (status == 429 and not quota and "rate-limited upstream" in reason)):
            raise ModelUnavailable("Free model unavailable. 当前免费模型上游繁忙或暂不可用。")
        msg = {401: "Check the OpenRouter key. 请检查服务端的 OpenRouter 密钥。", 402: "Free models unavailable for this key. 该密钥暂不能使用免费模型。",
               429: "Rate or quota limit. OpenRouter 限制了请求频率或免费额度。"}
        message = "OpenRouter HTTP %d. %s" % (status, msg.get(status, "Free model unavailable. 免费模型暂时无法完成请求。"))
        if status in (408, 425) or 500 <= status < 600 or (status == 429 and not quota):
            raise RetryableModelError(message)
        raise RuntimeError(message)

    def candidates(self, key):
        with self.catalog_lock:
            if time.monotonic() >= self.expires:
                response = self.request(CATALOG, key)
                catalog = response.get("data") if isinstance(response, dict) else None
                if not isinstance(catalog, list) or not all(isinstance(row, dict) for row in catalog):
                    raise RetryableModelError("Invalid OpenRouter model catalog. 未收到有效模型目录。")
                self.rows = free_candidates(catalog) + [row for row in catalog if row.get("id") == "openrouter/free"]
                self.expires = time.monotonic() + 900 if self.rows else 0
            if not self.rows:
                raise RetryableModelError("No eligible free text model. OpenRouter 当前没有符合条件的免费文字模型。")
            return self.rows

    def reserve(self, candidates, tried):
        with self.routing_lock:
            now = time.monotonic()
            available = [row for row in candidates if row["id"] not in tried
                         and self.busy_until.get(row["id"], 0) <= now]
            if not available:
                return None
            row = min(available, key=lambda item: self.in_flight[item["id"]])
            self.in_flight[row["id"]] += 1
            return row

    def answer(self, instructions, payload):
        path = os.environ.get("DEEPREAD_OPENROUTER_KEY_FILE", "")
        try:
            key = self.api_key or Path(path).read_text().strip()
            if not key or not key.isascii() or any(c.isspace() for c in key):
                raise ValueError()
        except (OSError, ValueError):
            raise RuntimeError("Set an OpenRouter key on the server. 请在服务端配置 OpenRouter 密钥。") from None
        candidates = self.candidates(key)
        messages = [{"role": "system", "content": instructions},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
        tried = set()
        last_error = "Free models busy. 当前免费模型上游繁忙，请稍后重试。"
        for _ in range(3):
            row = self.reserve(candidates, tried)
            if not row:
                break
            model = row["id"]
            tried.add(model)
            try:
                body = {"model": model, "provider": {"max_price": PRICE_CAP}, "messages": messages}
                params = row.get("supported_parameters") or []
                if "structured_outputs" in params:
                    body["response_format"] = {"type": "json_schema", "json_schema": {"name": "reading_answer", "strict": True, "schema": SCHEMA}}
                elif "response_format" in params:
                    body["response_format"] = {"type": "json_object"}
                return read_answer(self.request("/chat/completions", key, body), model)
            except ModelUnavailable as error:
                if len(candidates) > 1:
                    with self.routing_lock:
                        self.busy_until[model] = time.monotonic() + 60
                last_error = str(error)
            finally:
                with self.routing_lock:
                    self.in_flight[model] -= 1
        raise RetryableModelError(last_error)
