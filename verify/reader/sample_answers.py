"""Fixed replies for the two sample EPUBs. The SDL driver taps the last suggested question."""
STORY = {
    "en": [
        ("The lighthouse still helps both shores, but the new road changes what each side gains. "
         "The west still depends on safe shipping. The east only needs the light when the road closes.\n\n"
         "The treaty fixes a promise. It can’t fix how valuable that promise will be ten years later.",
         ["Who benefits from the lighthouse?", "What did the road change?", "Could ships pay a toll?",
          "What happens if the light goes out?", "How do we measure each side’s benefit?",
          "Can either side run it alone?", "Why keep a backup route?", "Why would the east still contribute?"]),
        ("The east may rarely use the sea route now. But a flood could close the road for weeks. "
         "Keeping the light on is a way to insure against that loss.\n\n"
         "There is room for a bargain if protection matters enough to the east and the west needs a partner.",
         ["How could they price that insurance?", "Who decides when to repair the light?",
          "How could the two shores split the cost?"]),
        ("Suppose the lamp costs $10,000 a year. The west can spare $8,000 and the east values its backup "
         "route at $3,000. A $2,500 contribution from the east would leave both sides better off.\n\n"
         "An equal split would fail. The east would be paying more than the light is worth to it.",
         ["When should they renegotiate?", "What if the new road becomes safer?"]),
    ],
    "zh": [
        ("灯塔依然照着两岸，但新公路改变了它对东岸的价值。西岸每天都要靠灯塔引航，东岸可能只有公路中断时才走海路。\n\n"
         "条约写下了当初的承诺，却不能保证十年后双方仍能从中得到同样的好处。",
         ["谁从灯塔获益？", "新公路改变了什么？", "能按船次收费吗？", "如果灯灭了会怎样？",
          "怎样衡量两岸各自的收益？", "西岸能单独负担吗？", "为什么要留一条备用航路？", "东岸为什么还愿意出钱？"]),
        ("东岸平常走陆路，但一场洪水可能让公路中断几周。出钱维护灯塔，就像为这段时间的运输买保险。\n\n"
         "只要东岸觉得这份保障值钱，西岸又需要有人分担开销，双方就还有协商的余地。",
         ["这份保险值多少钱？", "什么时候修灯塔，谁说了算？", "两岸怎样分摊费用？"]),
        ("假设灯塔每年要花十万元。西岸最多愿出八万，东岸觉得备用航路值三万。东岸出两万五，剩下七万五由西岸负担，双方都觉得划算。\n\n"
         "要是各出一半，东岸得付五万，超过了它从灯塔得到的好处。",
         ["什么时候该重新商量？", "如果新公路更安全了呢？"]),
    ],
}


def answer(selection, history, question, mode, data_dir):
    lang = selection["answer_language"]
    story = STORY[lang]
    if history and question != story[len(history) - 1][1][-1]:
        raise ValueError("Unexpected follow-up")
    reply, options = story[len(history)]
    return {"answer": reply, "followups": options, "model": "Demo" if lang == "en" else "演示样例", "sources": []}
