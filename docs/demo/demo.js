"use strict";

const byId = id => document.getElementById(id);
const turns = [];
let current = null;
let lang = new URLSearchParams(location.search).get("lang") === "zh" ? "zh" : "en";

function markdown() {
  const ui = copy[lang];
  const sections = [
    "# " + ui.book + " · " + ui.chapter,
    "_" + ui.attribution + "_",
    "## " + ui.highlight, "> " + ui.quote,
  ];
  if (turns.length) sections.push("## " + ui.conversation);
  turns.forEach(({topic, parent}, index) => {
    const [question, answer] = topics[topic][lang];
    sections.push("### " + (index + 1) + ". " + question);
    if (parent !== null) sections.push("_" + ui.parent + " #" + (parent + 1) + "_");
    sections.push(answer);
  });
  sections.push("## " + ui.notes, byId("notes").value);
  return sections.join("\n\n") + "\n";
}

function select(topic) {
  const prior = turns.findIndex(turn => turn.parent === current && turn.topic === topic);
  current = prior < 0 ? turns.push({topic, parent: current}) - 1 : prior;
  show();
}

function discussion() {
  const active = topics[turns[current].topic];
  const [question, answer] = active[lang];
  byId("question").textContent = question;
  byId("answer").textContent = answer;
  const path = new Set();
  for (let i = current; i !== null; i = turns[i].parent) path.add(turns[i].topic);
  const options = active.next.filter(topic => !path.has(topic));
  byId("choices").replaceChildren();
  byId("conversation").querySelector("h3").textContent = options.length ? copy[lang].follow : copy[lang].branches;
  if (!options.length) {
    const button = document.createElement("button");
    button.textContent = copy[lang].follow;
    button.onclick = () => { current = 0; show(); };
    byId("choices").append(button);
  }
  for (const topic of options) {
    const button = document.createElement("button");
    button.textContent = topics[topic][lang][0];
    button.onclick = () => select(topic);
    byId("choices").append(button);
  }
}

function show(preview = false, focus = true) {
  const page = preview ? "preview" : current === null ? "book" : "conversation";
  for (const id of ["book", "conversation", "preview"]) byId(id).hidden = id !== page;
  byId("readLabel").hidden = page !== "book";
  byId("previous").hidden = page === "book";
  byId("markdown").hidden = preview;
  byId("reset").hidden = !turns.length && !byId("notes").value;
  byId("spread").classList.toggle("reading", page === "book");
  if (preview) {
    byId("text").textContent = markdown();
    byId("text").scrollTop = 0;
  }
  if (page === "conversation") discussion();
  if (focus) {
    byId(page).querySelector("h2").focus({preventScroll:true});
    const top = byId("page").getBoundingClientRect().top;
    if (top < 0 || top > innerHeight / 4) byId("page").scrollIntoView({block:"start"});
  }
}

function localize() {
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  document.title = copy[lang].title;
  for (const el of document.querySelectorAll("[data-key]")) el.textContent = copy[lang][el.dataset.key];
  byId("language").textContent = lang === "zh" ? "English" : "中文";
  byId("language").lang = lang === "zh" ? "en" : "zh-CN";
  show(!byId("preview").hidden, false);
}

byId("language").onclick = () => {
  lang = lang === "en" ? "zh" : "en";
  localize();
};
byId("highlight").onclick = byId("explain").onclick = () => select("explain");
byId("previous").onclick = () => {
  if (byId("preview").hidden) current = turns[current].parent;
  show();
};
byId("markdown").onclick = () => show(true);
byId("notes").oninput = () => {
  const text = byId("text");
  text.textContent = markdown();
  text.scrollTop = text.scrollHeight;
  byId("reset").hidden = !turns.length && !byId("notes").value;
};
byId("save").onclick = () => {
  const url = URL.createObjectURL(new Blob([markdown()], {type:"text/markdown;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = copy[lang].quote.replace(/[.。]$/, "") + ".md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
};
byId("reset").onclick = () => {
  if (!confirm(copy[lang].confirm)) return;
  turns.length = 0;
  current = null;
  byId("notes").value = "";
  byId("text").textContent = "";
  show();
};
localize();
