"use strict";
const $ = (id) => document.getElementById(id);
const locale = localStorage.getItem("deepread.language") || (navigator.language.startsWith("zh") ? "zh" : "en");
const tr = (en, zh) => locale === "zh" ? zh : en;
document.documentElement.lang = tr("en","zh-CN");
if (locale === "zh") document.querySelectorAll("[data-zh]").forEach(node => node.textContent=node.dataset.zh);
$("language").textContent = tr("中文","English");
$("answerLang").value=locale;
$("language").onclick = () => {
  localStorage.setItem("deepread.language",tr("zh","en"));
  location.reload();
};
const readerOnly=document.body.hasAttribute("data-reader");
if (readerOnly) {
  $("start").querySelector("p").hidden = true;
  $("credential").pattern="[0-9]{8}";
  $("credential").inputMode="numeric";
  $("credential").maxLength=8;
  $("login").querySelector("p").textContent=tr("Request a code in Settings on your server.","请在主机设置中生成配对码。");
  $("loginForm").querySelector("span").textContent=tr("8-digit pairing code","八位配对码");
}
const state = {
  token: sessionStorage.getItem("deepread.token") || "",
  session: 0, threads: [], thread: null, cursor: 0, currentId: "", version: "",
  route: 0, busy: false, syncing: false, parent: "", signedIn: false,
  drafts: new Map(), attempts: new Map()
};
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function button(text, action, className) {
  const node = element("button", text, className);
  node.type = "button";
  node.addEventListener("click", () => run(action));
  return node;
}
function notify(message = "") {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}
async function run(action) {
  try { await action(); } catch (error) { if (error.name !== "AbortError") notify(error.message); }
}
async function api(path, options = {}) {
  const session = state.session;
  let response;
  try {
    response = await fetch("/api/" + path, {
      method: options.method || "GET", cache: "no-store", credentials: "omit",
      headers: {
        Authorization: "Bearer " + state.token,
        "X-DeepRead-Followups": "8",
        ...(options.body ? {"Content-Type": "application/json"} : {})
      },
      ...(options.body ? {body: JSON.stringify(options.body)} : {})
    });
  } catch {
    throw new Error(tr("Cannot reach your reading server.","未能连接个人服务。请确认服务已运行，再试一次。"));
  }
  const payload = await response.json().catch(() => ({}));
  if (session !== state.session) throw new DOMException("登录状态已变更", "AbortError");
  if (!response.ok) {
    if (response.status === 401 && state.signedIn) signOut();
    const error = new Error(response.status === 401 ? tr("Sign in again or request a new code.","请重新登录或生成新配对码。")
        : payload.error || "HTTP " + response.status);
    error.status = response.status;
    throw error;
  }
  return payload;
}
function signOut() {
  state.session++;
  sessionStorage.removeItem("deepread.token");
  Object.assign(state, {token:"", signedIn:false, threads:[], currentId:"", thread:null, parent:"", version:"", busy:false});
  state.drafts.clear(); state.attempts.clear();
  for (const id of ["reading","books","engine","devices","pairCode"]) $(id).replaceChildren();
  $("question").value = "";
  $("choices").onchange=null; $("start").reset(); $("choices").replaceChildren(); $("choices").hidden=true;
  $("modelForm").reset(); $("archiveState").textContent=""; $("urls").textContent="";
  history.replaceState(null,"",location.pathname);
  $("login").hidden = false;
  $("library").hidden = $("navigation").hidden = $("settings").hidden = true;
  notify(); $("credential").focus();
}
async function login(token) {
  state.session++;
  state.token = "";
  const clean=token.trim();
  state.token = /^\d{8}$/.test(clean) ? (await api("pair",{method:"POST",body:{code:clean}})).token : clean;
  const data = await api("threads");
  const {modes} = await api("modes");
  $("mode").replaceChildren(...modes.map(m => new Option(m[locale],m.id)));
  state.threads = data.threads;
  state.cursor = data.cursor;
  sessionStorage.setItem("deepread.token",state.token);
  state.signedIn = true;
  $("login").hidden = true;
  $("navigation").hidden = false;
  $("credential").value = "";
  notify();
  await renderRoute();
}
function showBooks() {
  const container = $("books");
  container.replaceChildren();
  const groups = new Map();
  for (const thread of state.threads) {
    const key = thread.selection.book_id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(thread);
  }
  const books = groups.size, highlights = state.threads.length;
  $("libraryCount").textContent = tr(
    books + (books === 1 ? " book · " : " books · ") + highlights + (highlights === 1 ? " highlight" : " highlights"),
    books + " 本书 · " + highlights + " 段划线");
  $("libraryLayout").classList.toggle("empty", !groups.size);
  for (const items of groups.values()) {
    const {title,author} = items[0].selection;
    const group = element("section",undefined,"book-group");
    group.append(element("h2",title || tr("Untitled","未知书名"),"book-title"),element("p",author || tr("Unknown author","未知作者"),"muted"));
    for (const thread of items) {
      const a = element("a",undefined,"thread-link");
      a.href = "#thread/" + encodeURIComponent(thread.id);
      if (thread.id === state.currentId) a.setAttribute("aria-current","true");
      if (thread.selection.chapter) a.append(element("small",thread.selection.chapter));
      a.append(element("span",thread.selection.quote));
      group.append(a);
    }
    container.append(group);
  }
}
function safeSource(source) {
  try {
    const url = new URL(source.url);
    if (!["https:","http:"].includes(url.protocol)) return null;
    const a = element("a",source.title || url.hostname);
    a.href = url.href; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  } catch { return null; }
}
function selectParent(turn) {
  state.parent = turn.id;
  $("replyTo").textContent = tr("Reply to “","承接「") + turn.question + tr("”","」");
  $("question").focus();
}
function renderThread(thread) {
  const display = $("reading");
  display.replaceChildren();
  $("composer").hidden = !thread;
  if (!thread) {
    state.version = "";
    if (state.threads.length) display.append(element("p",tr("Choose a highlight or start a new conversation.","选择一处划线，查看讨论。"),"muted blank"));
    return;
  }
  const {selection,turns} = thread;
  const back = element("a",tr("‹ All highlights","‹ 全部划线"),"back");
  back.href = "#library";
  const source = element("div",undefined,"quotesource");
  source.append(element("p",[selection.title, selection.author, selection.chapter].filter(Boolean).join(" · "),"source-meta"));
  source.append(element("blockquote",selection.quote,"quote"));
  if (!readerOnly) source.append(button(tr("Delete conversation","删除这段对话"),async () => {
    if (!confirm(tr("Delete this conversation on synced devices? Archived Markdown will stay intact.","删除阅读服务中的全部问答？同步设备会移除这段对话，Obsidian 和 GitHub 的归档笔记会保留。"))) return;
    await api("threads/" + encodeURIComponent(thread.id),{method:"DELETE"});
    await reloadThreads();
    location.hash = "library";
  },"subtle danger"));
  display.append(back,source,trail(thread));
  const latest = turns.filter(t => t.status === "done").at(-1);
  if (!turns.some(t => t.id === state.parent && t.status === "done")) state.parent = "";
  const parent = turns.find(t => t.id === state.parent) || latest;
  $("replyTo").textContent = parent ? tr("Reply to “","承接「") + parent.question + tr("”","」") : "";
  const turnMap = new Map(turns.map(t => [t.id,t]));
  for (const t of turns) {
    const row = element("article",undefined,"turn");
    row.id = "turn-" + t.id;
    row.tabIndex = -1;
    if (t.parent_id) {
      const previous = turnMap.get(t.parent_id);
      if (previous) row.append(element("p",tr("From · ","接着问 · ") + previous.question,"reply-context"));
    }
    row.append(element("h3",t.question));
    if (t.status === "done") {
      row.append(element("div",t.answer,"answer"));
      const model = t.model === "codex" ? tr("Codex","Codex（型号未记录）") : t.model || tr("Unknown","未记录");
      const details = [tr("Model · ","模型 · ") + model, t.checked_at || t.retrieved_at].filter(Boolean).join(" · ");
      if (details) row.append(element("p",details,"muted"));
      const sources = element("ul",undefined,"sources");
      for (const source of t.sources || []) {
        const link = safeSource(source);
        if (link) { const li = element("li"); li.append(link); sources.append(li); }
      }
      if (sources.childElementCount) row.append(sources);
      const suggests = element("div",undefined,"suggestions");
      for (const question of t.followups || []) suggests.append(button(question, () => submitQuestion(question,"ask",t.id)));
      const actions = element("div",undefined,"actions");
      actions.append(button(tr("Rephrase","换个讲法"),() => submitQuestion(tr("Explain it step by step with a concrete example.","换个讲法，举一个具体例子，逐步解释原因。"),"rephrase",t.id)),button(tr("Reply here","从这一轮追问"),() => selectParent(t)));
      row.append(suggests,actions);
    } else if (t.status === "error") {
      row.append(element("p",t.error || tr("No answer received.","这次回答未能完成。"),"error"));
      row.append(button(tr("Retry","重新请求此回答"),async () => {
        if (!confirm(tr("Retrying can trigger a second charge. Continue?","重新请求可能会产生一次新的模型调用。继续吗？"))) return;
        await api("turns/" + encodeURIComponent(t.id) + "/retry",{method:"POST",body:{}});
        await refreshThread();
      }));
    } else {
      const status = element("p",t.status === "running" ? tr("Answering…","正在回答…") : tr("Queued…","等待回答…"),"muted");
      status.setAttribute("role","status"); row.append(status);
    }
    display.append(row);
  }
  $("send").disabled = !parent || state.busy;
  $("question").disabled = !parent;
}
async function refreshThread() {
  const id = state.currentId;
  if (!id) return;
  const data = await api("threads/" + encodeURIComponent(id));
  if (id !== state.currentId) return;
  const version = JSON.stringify(data);
  if (version !== state.version) {
    state.thread = data; state.version = version; renderThread(data);
  }
}
async function reloadThreads() {
  const data = await api("threads");
  state.threads = data.threads; state.cursor = data.cursor;
  showBooks();
}
async function sync() {
  if (!state.signedIn || state.syncing || document.hidden || $("library").hidden) return;
  state.syncing = true;
  try {
    const {changes,cursor} = await api("changes?since=" + encodeURIComponent(state.cursor || 0));
    if (changes.length) {
      const before = state.cursor;
      await reloadThreads();
      if (state.currentId && !state.threads.some(t => t.id === state.currentId)) {
        location.hash = "library"; return;
      }
      if (changes.some(c => c.thread_id === state.currentId) || state.cursor > before) await refreshThread();
    } else state.cursor = Math.max(state.cursor,cursor);
  } finally { state.syncing = false; }
}
function uniqueID() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes,b => b.toString(16).padStart(2,"0")).join("");
}
async function submitQuestion(question,mode,parentId,clearInput = false) {
  if (state.busy || !question.trim() || !state.currentId || !parentId) return;
  const threadId = state.currentId;
  const key = JSON.stringify([threadId,parentId,mode,question]);
  if (!state.attempts.has(key)) state.attempts.set(key,uniqueID());
  state.busy = true; $("send").disabled = true;
  try {
    await api("turns",{method:"POST",body:{id:state.attempts.get(key),thread_id:threadId,parent_id:parentId,mode,question}});
    state.attempts.delete(key);
    if (clearInput) {
      state.drafts.delete(threadId);
      if (threadId === state.currentId) $("question").value = "";
    }
    if (state.currentId === threadId) {
      state.parent = "";
      await refreshThread();
    }
    notify();
  } finally {
    state.busy = false;
    $("send").disabled = !state.thread?.turns?.some(t => t.status === "done");
  }
}
async function renderRoute() {
  if (!state.signedIn) return;
  const route = ++state.route;
  if (state.currentId) state.drafts.set(state.currentId,$("question").value);
  let path = location.hash.slice(1);
  const settings = path === "settings";
  $("library").hidden = settings; $("settings").hidden = !settings;
  for (const [id, active] of [["navLibrary",!settings],["navSettings",settings]]) {
    if (active) $(id).setAttribute("aria-current","page"); else $(id).removeAttribute("aria-current");
  }
  state.currentId = ""; state.thread = null; state.version = ""; state.parent = "";
  if (settings) { await loadSettings(route); return; }
  let id = "";
  try { if (path.startsWith("thread/")) id = decodeURIComponent(path.slice(7)); } catch {}
  state.currentId = id;
  const starting = path === "new" || (!id && !state.threads.length);
  $("start").hidden = !starting;
  $("libraryLayout").classList.toggle("new",starting);
  $("libraryLayout").classList.toggle("thread-open",Boolean(id));
  showBooks(); renderThread(null); $("reading").hidden=starting; $("question").value = state.drafts.get(id) || "";
  if (id) {
    try { await refreshThread(); }
    catch (error) {
      if (route === state.route && [404,410].includes(error.status)) location.hash = "library";
      throw error;
    }
  }
  window.scrollTo(0,0);
}

async function loadSettings(route) {
  $("admin").hidden = $("privileges").hidden = true;
  $("pairCode").textContent = "";
  if (readerOnly) { $("privileges").hidden=false; return; }
  try {
    const [config, data] = await Promise.all([api("config"), api("devices")]);
    if (route !== state.route) return;
    $("admin").hidden = false;
    $("engine").textContent = [config.answer_provider, config.model, config.has_key ? tr("API key saved","已保存密钥") : ""].filter(Boolean).join(" · ");
    $("urls").textContent = config.reader_urls.join(" · ") || tr("For LAN access use your server’s LAN IP and published reader port (usually 8766).","局域网访问请使用主机局域网 IP 和已开放的阅读端口（通常为 8766）。");
    $("modelForm").hidden = config.locked;
    $("provider").value = config.provider;
    updateProvider();
    $("endpoint").value = config.base_url;
    $("model").value = config.model;
    const archive = config.archive;
    $("archiveState").textContent = !archive ? tr("Disabled","未启用") :
      [archive.mode === "git" ? "GitHub" : tr("Local","本地"),archive.directory,
       archive.status === "synced" ? new Date(archive.synced_at).toLocaleString(locale)
       : archive.message || tr("Preparing…","正在准备…")].join(" · ");
    const list = $("devices");
    list.replaceChildren();
    for (const device of data.devices) {
      const row = element("li", device.name + " ");
      row.append(button(tr("Unpair","解除配对"), async () => {
        if (!confirm(tr("Unpair this device?","解除这台设备的配对？"))) return;
        await api("devices/" + encodeURIComponent(device.id), {method:"DELETE"});
        await loadSettings(route);
      }));
      list.append(row);
    }
  } catch (error) {
    if (error.status !== 403) throw error;
    if (route === state.route) $("privileges").hidden = false;
  }
}

$("loginForm").addEventListener("submit", e => {
  e.preventDefault();
  run(() => login($("credential").value));
});
$("logout").addEventListener("click", signOut);
$("pair").addEventListener("click", () => run(async () => {
  const result = await api("pairing", {method:"POST", body:{name:tr("Reader","KOReader 阅读器")}});
  $("pairCode").textContent = result.code + tr(" (valid for 5 minutes)","（5 分钟有效）");
}));
$("composer").addEventListener("submit", e => {
  e.preventDefault();
  const last = state.thread?.turns.filter(t => t.status === "done").at(-1);
  run(() => submitQuestion($("question").value.trim(), "ask", state.parent || last?.id, true));
});
window.addEventListener("hashchange", () => run(renderRoute));
window.setInterval(() => run(sync), 3500);
document.addEventListener("visibilitychange", () => { if (!document.hidden) run(sync); });

function trail(thread) {
  const box = element("details",undefined,"trail");
  box.open = thread.turns.length > 1;
  box.append(element("summary", tr("Reading trail","阅读路径")+" · "+thread.turns.length));
  const roots = element("ol");
  const children = new Map([[null,roots]]);
  for (const turn of thread.turns) {
    const item=element("li");
    item.append(button(turn.question, () => $("turn-"+turn.id).focus()));
    const list=element("ol");
    children.set(turn.id,list);
    item.append(list);
    (children.get(turn.parent_id) || roots).append(item);
  }
  box.append(roots);
  async function download(format) {
    const data = await api("threads/"+encodeURIComponent(thread.id)+"/trail");
    const title = (thread.selection.title || "DeepRead").replace(/[<>:"/\\|?*\x00-\x1F]/g," ").slice(0,44);
    const name = title + "-" + thread.id.slice(-6).replace(/[^\w-]/g,"");
    if (format === "canvas") exportFile(name+".canvas",JSON.stringify(data.canvas,null,2),"application/json");
    else exportFile(name+".md",data.markdown,"text/markdown");
  }
  const links=element("div",undefined,"actions");
  links.append(button("↓ Markdown",()=>download("md")),button("↓ Obsidian Canvas",()=>download("canvas")));
  box.append(links);
  const matches = relatedPassages(thread,state.threads);
  if (matches.length) box.append(element("h3",tr("Shared words in other books","其他书中也提到")));
  for (const {item,common} of matches) {
    const link=element("a",(item.selection.title || tr("Untitled","未命名"))+" · "+common.slice(0,3).join(" / "));
    link.href="#thread/"+encodeURIComponent(item.id);
    box.append(link);
  }
  return box;
}

function updateProvider() {
  const provider=$("provider").value;
  $("address").hidden = !["openai","ollama"].includes(provider);
  $("model").required = !$("address").hidden;
  $("keyField").hidden = provider==="codex";
  $("key").value = $("model").value = $("endpoint").value = "";
  $("endpoint").placeholder = provider==="ollama" ? "http://127.0.0.1:11434" : "https://api.openai.com/v1";
}
$("provider").onchange=updateProvider;
$("modelForm").onsubmit = event => {
  event.preventDefault();
  const body = {provider:$("provider").value, base_url:$("endpoint").value,
    model:$("model").value, api_key:$("key").value};
  $("key").value="";
  run(async () => {
    await api("config",{method:"PUT",body});
    $("result").textContent="";
    notify(tr("Model settings saved.","模型设置已保存。"));
    if (location.hash==="#settings") await loadSettings(state.route);
  });
};
$("test").onclick = () => run(async () => {
  $("test").disabled=true; $("result").textContent=tr("Waiting for model…","等待模型回答…");
  try {
    const result = await api("diagnose",{method:"POST",body:{}});
    $("result").textContent=tr("Connected · ","连接成功 · ")+result.model;
    notify();
  } catch(error) {
    $("result").textContent=error.message;
  } finally { $("test").disabled=false; }
});
$("file").onchange = () => run(async () => {
  const file=$("file").files[0];
  if (!file) return;
  if (file.size>20*1024*1024) throw new Error(tr("Select a file smaller than 20 MB.","请选择小于 20 MB 的文件。"));
  const entries=clippings(await file.text());
  $("choices").replaceChildren(new Option(tr("Pick one highlight","选择一处划线"),""),
    ...entries.map(({title,quote},i)=>new Option(title.slice(0,32)+" · "+quote.slice(0,60),i)));
  $("choices").hidden=!entries.length;
  $("choices").onchange=()=>{
    const clip=entries[$("choices").value];
    if (clip) {
      $("title").value=clip.title; $("quote").value=clip.quote;
      $("first").value=""; updateFirst();
    }
  };
  notify(entries.length?"":tr("No English or Chinese highlights found.","没有找到中英文划线。"));
});
$("new").onclick=()=>{location.hash="new"; $("quote").focus();};
function updateFirst() {
  $("begin").textContent=$("first").value.trim()?tr("Ask question","发送问题"):tr("Explain this","展开讲讲");
}
$("first").oninput=updateFirst;
$("start").onsubmit = event => {
  event.preventDefault();
  run(async () => {
    const title=$("title").value.trim(), quote=$("quote").value.trim(), question=$("first").value.trim();
    if (!quote || $("begin").disabled) return;
    if (quote.length>40000) throw new Error(tr("Select a shorter passage.","请缩短选段。"));
    const selection={title,quote,book_id:"web:"+(title||"untitled"),ui_language:locale,
      answer_language:$("answerLang").value,reading_mode:$("mode").value};
    const key=JSON.stringify([selection,question]);
    if (!state.attempts.has(key)) state.attempts.set(key,{thread_id:uniqueID(),id:uniqueID()});
    const ids=state.attempts.get(key);
    selection.anchor=ids.thread_id;
    $("begin").disabled=true;
    try {
      await api("turns",{method:"POST",body:{...ids,selection,mode:question?"ask":"explain",
        question:question||(selection.answer_language==="zh"?"展开讲讲":"Explain this")}});
      state.attempts.delete(key);
      $("title").value=$("quote").value=$("first").value=""; updateFirst();
      notify();
      await reloadThreads();
      location.hash="thread/"+ids.thread_id;
    } finally { $("begin").disabled=false; }
  });
};

run(async () => {
  if (location.hash.startsWith("#start/")) {
    const ticket=location.hash.slice(7);
    history.replaceState(null,"",location.pathname);
    const result=await api("start",{method:"POST",body:{ticket}});
    return login(result.token);
  }
  if (location.hash.startsWith("#clip/")) {
    const clip = new URLSearchParams(location.hash.slice(6));
    history.replaceState(null,"","#new");
    $("title").value=(clip.get("title")||"").slice(0,480);
    $("quote").value=clip.get("quote")||"";
  }
  if (state.token) await login(state.token);
});
