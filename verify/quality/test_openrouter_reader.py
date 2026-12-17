import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server.openrouter_reader import CATALOG, ModelUnavailable, OpenRouterReader, free_candidates, read_answer


def entry(name, price="0", params=("reasoning", "response_format")):
    return {"id": name, "pricing": {"prompt": price, "completion": "0"},
            "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
            "supported_parameters": list(params)}


def completion(model):
    content = {"answer": "这是测试正文。", "followups": ["问题%d？" % n for n in range(8)]}
    return {"model": model, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]}


class OpenRouterTests(unittest.TestCase):
    def test_free_models_keep_catalog_rank_and_zero_cost(self):
        rows = [entry("paid", "1"), entry("paid:free", "0.1"), entry("tool:free", params=["tools"]),
                entry("a:free"), entry("b:free"), entry("new/preview"), entry("bad:free", "unknown")]
        surcharge = entry("fee:free")
        surcharge["pricing"]["request"] = "0.001"
        self.assertEqual([m["id"] for m in free_candidates(rows + [surcharge])], ["a:free", "b:free", "new/preview"])

    def test_authenticated_catalog_routing_and_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"key"
            path.write_text("test-only")
            provider = OpenRouterReader()
            responses = [{"data":[entry("high:free"), entry("next:free")]}, ModelUnavailable("上游忙"), completion("next:free"),
                         {"data":[entry("openrouter/free"), entry("tool:free",params=["tools"])]}, completion("new:free")]
            with patch.dict(os.environ, DEEPREAD_OPENROUTER_KEY_FILE=str(path)), patch.object(provider, "request", side_effect=responses) as call:
                self.assertEqual(provider.answer("规则", {"quote":"选文"})["model"], "next:free")
                self.assertEqual(call.call_args_list[0].args, (CATALOG, "test-only"))
                first = call.call_args_list[1].args[2]
                self.assertEqual(first["model"], "high:free")
                self.assertEqual(first["provider"]["max_price"], {"prompt":0,"completion":0,"request":0})
                self.assertEqual(first["messages"][0]["role"], "system")
                provider.expires = 0
                self.assertEqual(provider.answer("规则", {})["model"], "new:free")
                self.assertEqual(call.call_args.args[2]["model"], "openrouter/free")

    def test_only_model_specific_errors_allow_fallback(self):
        reader = OpenRouterReader()
        for status, text, retry in [(429, "temporarily rate-limited upstream", True),
                                    (429, "daily limit", False), (401, "invalid key", False),
                                    (404, "guardrail restrictions and data policy", False)]:
            with self.subTest(status=status, text=text):
                with patch("server.openrouter_reader._http", return_value=(status, text.encode())), self.assertRaises(RuntimeError) as failure:
                    reader.request("/chat/completions", "test-only", {"model": "example:free"})
                self.assertEqual(isinstance(failure.exception, ModelUnavailable), retry)
                self.assertNotIn("test-only", str(failure.exception))

    def test_truncated_answer_and_duplicate_questions_are_not_saved(self):
        reply = completion("test:free")
        reply["choices"][0]["finish_reason"] = "length"
        with self.assertRaises(RuntimeError):
            read_answer(reply, "test:free")
        reply = completion("test:free")
        reply["choices"][0]["message"]["content"] = json.dumps({"answer":"正文","followups":["重复"]*8})
        with self.assertRaises(RuntimeError):
            read_answer(reply, "test:free")
