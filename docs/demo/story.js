"use strict";

const copy = {
  en: {
    title: "DeepRead · Interactive demo",
    github: "Star on GitHub",
    lead: "Turn every highlight into ", headline: "a conversation.",
    subtitle: "Try the KOReader reading companion with a sample book and scripted answers.",
    edition: "DeepRead editions", book: "Two Shores", excerpt: "Book excerpt",
    back: "Back", reset: "Restart", chapter: "The lighthouse",
    quote: "The treaty stood, but the will to act together changed.",
    paragraph: "Two towns shared a lighthouse. At first, ships from both shores passed it every day. Then the eastern town built a road. Its merchants traded their boats for carts. Across the bay, the western town still sent every shipment by sea.",
    ending: "The lamp needed just as much oil as before. At the next meeting, the two keepers brought very different ideas about who should pay for it.",
    explain: "Explain this", follow: "Ask a follow-up", preview: "Your Markdown",
    notes: "My notes", hint: "Download to keep your notes. This demo forgets them when you close or reload the tab.",
    save: "Download .md", privacy: "No sign-in. Everything stays in this tab.",
    install: "Set up DeepRead", confirm: "Clear the conversation and your notes and start over?",
    highlight: "Highlight", conversation: "Conversation", parent: "Follow-up to",
    attribution: "DeepRead demo · Scripted answers", branches: "Explore another question",
  },
  zh: {
    title: "DeepRead 划线深读 · 互动演示",
    github: "GitHub 加星", lead: "让每一次划线，", headline: "成为一次知识探索。",
    subtitle: "用一段书摘体验 KOReader 划线深读。演示中的回答均为预先撰写的示例。",
    edition: "划线深读文库", book: "同盟与共同利益", excerpt: "书摘",
    back: "返回", reset: "重新开始", chapter: "共同防务",
    quote: "条约仍在，共同行动的意愿却会改变。",
    paragraph: "海湾两岸的居民合建了一座灯塔。起初，两边的商船都每天经过这里。几年后，东岸多了一条陆路，西岸仍靠海运。灯塔依然有用，两边却需要重新商量，各出多少人手维护它。",
    ending: "当初约定的费用，与后来愿意多出的一份力，是两件可以分开讨论的事。",
    explain: "展开讲讲", follow: "继续追问", preview: "预览 Markdown",
    notes: "我的手记", hint: "关闭或刷新页面后，演示内容会清空。请先下载笔记以保存手记。",
    save: "下载 .md", privacy: "无需登录。内容仅保留在当前页面。", install: "安装划线深读",
    confirm: "清空所有问答和手记，重新开始吗？", highlight: "原文",
    conversation: "深读对话", parent: "追问自", attribution: "划线深读演示 · 预设回答", branches: "探索其他问题",
  },
};

const topics = {
  explain: {
    en: ["Explain this", "The road changed the value of the lighthouse. The west still needs it every night. The east might only need it when a flood closes the road.\n\nThe treaty kept the price of cooperation fixed while the benefits drifted apart. Would you still pay half the bill for a light you almost never use?"],
    zh: ["展开讲讲", "新公路改变了灯塔对两岸的价值。西岸每天夜里都需要它，东岸可能只有在洪水冲断公路时才走海路。\n\n双方当初说好的费用没变，从中得到的好处却拉开了距离。换作你，还会愿意为一盏几乎用不到的灯付一半的钱吗？"],
    next: ["split", "backup", "fee", "dark", "value", "solo", "promise", "east"],
  },
  split: {
    en: ["How could they split the cost?", "Suppose the lamp costs $10,000 a year. The west would pay up to $8,000 for safe shipping. The east values its backup route at $3,000.\n\nIf the east pays $2,500 and the west pays $7,500, each saves $500 against what the light is worth to them. An equal split would cost the east $2,000 more than it gains."],
    zh: ["两岸怎样分摊费用？", "假设灯塔每年要花一万元。为了航运安全，西岸最多愿出八千元。东岸觉得备用航路值三千元。\n\n如果东岸出两千五，西岸出七千五，双方各有五百元的余地。要是各出一半，东岸就得比它得到的好处多付两千元。"],
    next: ["safer", "value", "promise"],
  },
  backup: {
    en: ["Why keep a backup route?", "Imagine a flood washing away the eastern bridge on harvest day. The fruit has to reach market before it spoils. A working sea route gives the growers a choice while the bridge is rebuilt.\n\nCounting how often they sailed last year misses the cost of the one lost harvest."],
    zh: ["为什么要留一条备用航路？", "想象一下，收获当天洪水冲垮了东岸的桥。水果得赶在腐烂前运到市场。只要海路还通，果农就能在修桥期间把货送出去。\n\n光数去年出了几次海，就会漏掉一次绝收的代价。"],
    next: ["value", "safer", "split"],
  },
  fee: {
    en: ["Could ships pay a toll?", "A ship can see the beam whether its captain has paid or not. The keeper can’t switch it off for one ship without risking the others.\n\nA harbor could collect dues when boats dock. That still leaves passing ships that never come into port."],
    zh: ["能按船次收费吗？", "无论船长有没有交钱，船上的人都能看到灯光。守塔人要是为了拦下一艘没付钱的船而关灯，别的船也会有危险。\n\n港口可以在船只靠岸时收取费用，但路过而不进港的船依旧能借光。"],
    next: ["east", "solo", "split"],
  },
  dark: {
    en: ["What if the lamp goes out?", "A western captain who usually enters the bay after sunset may now anchor outside until dawn. A few hours of delay can mean missing the morning market.\n\nOn a dry night, the eastern carts roll on as usual. The two shores experience the same outage very differently."],
    zh: ["如果灯灭了会怎样？", "平时靠灯光在日落后进湾的西岸船长，现在可能只能抛锚等到天亮。几个小时的耽搁，就足以错过早市。\n\n如果那天路况好，东岸的车队照常赶路。同一次熄灯给两岸带来的损失相差很大。"],
    next: ["solo", "backup", "value"],
  },
  value: {
    en: ["How much is a backup worth?", "Suppose the road closes one year in ten. If the eastern growers can ship by sea, they avoid $30,000 in losses that year. The average saving works out to $3,000 per year.\n\nThat’s a starting point. The growers still need boats, crews and a usable dock."],
    zh: ["备用航路值多少钱？", "假设公路平均每十年会有一年中断。如果那一年改走海路能帮东岸果农避免三万元的损失，平均下来，每年就能省三千元。\n\n这只是一个起点。果农还得找到船只、船员和可用的码头。"],
    next: ["safer", "split", "backup"],
  },
  solo: {
    en: ["Could the west run it alone?", "If safe shipping saves the west $12,000 a year and the light costs $10,000, the west has a reason to keep it on even if the east walks away.\n\nNow the east has a reason to hold out. The beam will reach its own ships anyway."],
    zh: ["西岸能独自负担吗？", "如果航运安全每年能为西岸省下一万两千元，而维护灯塔只要一万元，即使东岸退出，西岸也有理由继续点灯。\n\n这反倒让东岸有了拖延出资的理由。无论它愿不愿意付钱，灯光照样能指引它的船。"],
    next: ["fee", "promise", "split"],
  },
  promise: {
    en: ["Does the old promise still matter?", "The west may have built its docks expecting the east to pay half for decades. Those docks can’t move inland when the east builds a road.\n\nThe towns could honor the old split for two more harvests and agree on a review date. That gives the west time to adapt."],
    zh: ["当初的承诺还有用吗？", "西岸修码头时，可能一直指望东岸在未来几十年里分担一半费用。东岸修了公路，西岸可没法把码头搬到内陆。\n\n两岸可以约定，接下来两个收获季仍按原比例出资，然后重新协商。西岸也就有了调整的时间。"],
    next: ["safer", "split", "east"],
  },
  east: {
    en: ["Why would the east still contribute?", "If the west can’t afford the lamp alone, refusing to pay could leave the eastern growers without a route to market during a flood.\n\nThe east could pay a smaller share each year in exchange for a promise to keep the dock ready for emergencies."],
    zh: ["东岸为什么还愿意出钱？", "如果西岸无力独自维持灯塔，东岸拒绝出资的后果可能是洪水来临时，果农再也没有路把货运到市场。\n\n东岸可以每年少付一些，以此换取西岸的承诺，让码头随时可以应急。"],
    next: ["value", "backup", "split"],
  },
  safer: {
    en: ["What if the road gets safer?", "A stronger bridge could cut the chance of a closure from one year in ten to one in twenty. For a $30,000 loss each time, the average value of the sea route falls to $1,500 a year.\n\nWith the west willing to pay $8,000, they’re now $500 short of the $10,000 bill. Who else uses that light?"],
    zh: ["如果新公路更安全了呢？", "加固桥梁后，公路中断的可能性也许从十年一遇降到二十年一遇。每次损失仍为三万元，备用航路平均每年的价值就降到了一千五百元。\n\n加上西岸愿付的八千元，离一万元的开销还差五百元。还有谁也在借光呢？"],
    next: ["fee", "solo", "promise"],
  },
};
