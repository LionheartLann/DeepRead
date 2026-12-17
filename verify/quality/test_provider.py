import os
import unittest
from unittest.mock import patch

from server.model import ModelError, generate

SELECTION = {"title": "访谈", "author": "样本作者", "chapter": "同盟", "quote": "条约仍在，共同行动的意愿却会改变。"}
HISTORY = [{"question": "共同行动为什么会改变？", "answer": "各方的利益会变化。"}]


class AlternativeReader:
    name = "contract-fixture"

    def answer(self, instructions, payload):
        assert "样本作者" in instructions
        assert payload["quote"] == SELECTION["quote"]
        assert payload["history"] == HISTORY
        assert payload["mode"] == "rephrase"
        return {"answer": "用一个合作的例子来看。", "followups": ["共同利益从哪里来？", "成本怎样影响合作？"]}


class ProviderContract(unittest.TestCase):
    def test_service_call_with_a_replacement(self):
        with patch.dict(os.environ, {"DEEPREAD_ANSWER_PROVIDER": __name__ + ":AlternativeReader"}):
            result = generate(SELECTION, HISTORY, "换个讲法", "rephrase", None)
        self.assertEqual(result["model"], "contract-fixture（型号未记录）")
        self.assertEqual(result["followups"], ["共同利益从哪里来？", "成本怎样影响合作？"])

    def test_invalid_provider_does_not_fall_back(self):
        with patch.dict(os.environ, {"DEEPREAD_ANSWER_PROVIDER": "no-such-provider"}):
            with self.assertRaises(ModelError):
                generate(SELECTION, [], "解释", "explain", None)
