"""Export one reading conversation as a branching Markdown or JSON Canvas trail."""
from collections import defaultdict
from unicodedata import east_asian_width

from .archive import LABELS, clean_text, highlight_header, note_language, one_line


TRAIL = {
    "en": dict(title="Reading trail", pending="Waiting for an answer", running="Reading…",
               error="Answer unavailable"),
    "zh": dict(title="阅读路径", pending="等待回答", running="正在回答", error="回答失败"),
}


def _steps(thread):
    children = defaultdict(list)
    for turn in thread["turns"]:
        children[turn["parent_id"]].append(turn)
    labels = TRAIL[note_language(thread["selection"])]
    numbers = {None: 0}
    stack = list(reversed(children[None]))
    while stack:
        turn = stack.pop()
        number = len(numbers)
        numbers[turn["id"]] = number
        status = turn["status"]
        answer = clean_text(turn["answer"]).strip() if status == "done" else labels[status]
        yield number, numbers[turn["parent_id"]], one_line(turn["question"]), answer
        stack.extend(reversed(children[turn["id"]]))


def markdown(thread):
    language = note_language(thread["selection"])
    parts = [highlight_header(thread["selection"]), "## " + TRAIL[language]["title"]]
    for number, parent, question, answer in _steps(thread):
        parts.append(f"### {number} · {question}")
        if parent:
            parts.append(f"{LABELS[language]['parent']} · {parent}")
        parts.append(answer)
    return "\n\n".join(parts) + "\n"


def _node(node_id, text):
    lines = 0
    for line in text.splitlines():
        units = sum(2 if east_asian_width(c) in ("W", "F") else 1 for c in line)
        lines += max(1, (units + 47) // 48)
    return dict(id=node_id, type="text", text=text, x=0, y=0, width=480,
                height=max(180, min(1100, 80 + lines * 26)))


def canvas(thread):
    nodes = [_node("highlight", highlight_header(thread["selection"]))]
    nodes[0]["color"] = "3"
    edges = []
    children = defaultdict(list)
    for number, parent, question, answer in _steps(thread):
        node = _node(f"turn-{number}", f"### {number} · {question}\n\n{answer}")
        nodes.append(node)
        children[parent].append(number)
        edges.append(dict(id=f"edge-{number}", fromNode=nodes[parent]["id"], fromSide="right",
                          toNode=node["id"], toSide="left"))

    # Reserve a band for each subtree, then center parents over their branches.
    gap = 60
    heights = [node["height"] for node in nodes]
    for index in reversed(range(len(nodes))):
        span = sum(heights[child] + gap for child in children[index]) - gap
        heights[index] = max(heights[index], span)
    for index, node in enumerate(nodes):
        top = node["y"]
        node["y"] += (heights[index] - node["height"]) // 2
        for child in children[index]:
            nodes[child].update(x=node["x"] + node["width"] + 120, y=top)
            top += heights[child] + gap
    return dict(nodes=nodes, edges=edges)
