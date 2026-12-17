import json
import unittest

from server.trails import canvas, markdown


def sample():
    def turn(key, parent, question):
        return dict(id=key, parent_id=parent, question=question, status="done",
                    answer="Answer to " + key)

    return dict(
        id="highlight",
        selection=dict(quote="A light blinks twice.\nThen darkness.", title="Night watch",
                       author="A. Reader", chapter="Signals", answer_language="en"),
        turns=[turn("highlight", None, "What is the signal?"),
               turn("a", "highlight", "Who sees it?"),
               turn("b", "highlight", "How bright is it?"),
               turn("c", "a", "How far away?")])


class ReadingTrails(unittest.TestCase):
    def test_markdown_follows_branches_without_becoming_a_second_managed_note(self):
        text = markdown(sample())
        self.assertIn("> A light blinks twice.\n> Then darkness.", text)
        self.assertIn("## Reading trail", text)
        self.assertNotIn("<!-- deepread:", text)
        self.assertLess(text.index("Who sees it?"), text.index("How far away?"))
        self.assertLess(text.index("How far away?"), text.index("How bright is it?"))
        self.assertIn("### 3 · How far away?\n\nFollow-up to · 2", text)
        self.assertIn("### 4 · How bright is it?\n\nFollow-up to · 1", text)
        for turn in sample()["turns"]:
            self.assertEqual(text.count(turn["answer"]), 1)

    def test_canvas_contains_all_turns_positions_and_parent_edges(self):
        graph = json.loads(json.dumps(canvas(sample())))
        nodes = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(len(nodes), 5)
        children = {}
        for edge in graph["edges"]:
            self.assertEqual((edge["fromSide"], edge["toSide"]), ("right", "left"))
            parent, child = nodes[edge["fromNode"]], nodes[edge["toNode"]]
            self.assertLess(parent["x"] + parent["width"], child["x"])
            children[child["text"].splitlines()[-1]] = parent["text"].splitlines()[-1]
        self.assertEqual(children, {"Answer to highlight": "> Then darkness.",
                                    "Answer to a": "Answer to highlight",
                                    "Answer to b": "Answer to highlight",
                                    "Answer to c": "Answer to a"})
        self.assertEqual(len({edge["id"] for edge in graph["edges"]}), 4)
        for index, node in enumerate(graph["nodes"]):
            self.assertEqual(node["type"], "text")
            for key in ("x", "y", "width", "height"):
                self.assertIsInstance(node[key], int)
            for other in graph["nodes"][:index]:
                if node["x"] == other["x"]:
                    self.assertGreater(node["y"], other["y"] + other["height"])
        text = "\n".join(node["text"] for node in nodes.values())
        self.assertIn("Night watch", text)
        for turn in sample()["turns"]:
            self.assertEqual(text.count(turn["question"]), 1)

    def test_unanswered_questions_have_a_status_without_service_diagnostics(self):
        thread = sample()
        thread["selection"].pop("answer_language")
        thread["turns"][2].update(status="error", answer="", error="sensitive diagnostics")
        thread["turns"][3].update(status="pending", answer="")
        for text in (markdown(thread), json.dumps(canvas(thread), ensure_ascii=False)):
            self.assertIn("原文", text)
            self.assertIn("等待回答", text)
            self.assertIn("回答失败", text)
            self.assertNotIn("sensitive diagnostics", text)
