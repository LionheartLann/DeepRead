-- Run through python3 -m verify.reader.run. All network replies come from the real server.
local plugin, scratch, base = arg[1], arg[2], arg[3]
package.path = scratch .. "/?.lua;" .. plugin .. "/?.lua;" .. package.path
local json = require("dkjson")
local english = arg[5] == "en"
local function L(zh, en) return english and en or zh end
package.loaded["gettext"] = {current_lang = L("zh_CN", "en_US")}
local pair_code = json.decode(assert(io.read("*l")))
local function rpc(method, path, credential, body)
    print(json.encode({method = method, path = path, token = credential, body = body}))
    io.flush()
    local reply = json.decode(assert(io.read("*l")))
    return reply[1], reply[2]
end

local stack, tasks, last_notice = {}, {}, nil
UIManager = {}
function UIManager:show(widget)
    if widget.kind == "toast" then last_notice = widget.text; return end
    stack[#stack + 1] = widget
end
function UIManager:close(widget)
    for i = #stack, 1, -1 do
        if stack[i] == widget then table.remove(stack, i); return end
    end
end
function UIManager:scheduleIn(delay, callback)
    tasks[#tasks + 1] = callback
end
function UIManager:unschedule(callback)
    for i = #tasks, 1, -1 do
        if tasks[i] == callback then table.remove(tasks, i) end
    end
end
local function tick()
    local action = table.remove(tasks, 1)
    if action then action(); return true end
end

local function widget(name)
    return {new = function(self, data)
        data.kind = name
        return setmetatable(data, {__index = self})
    end}
end
local Container = {}
function Container:extend(fields)
    return setmetatable(fields, {__index = self})
end
function Container:new(fields)
    local obj = self:extend(fields)
    obj:init()
    return obj
end
local connected, keyboard = true, 0
local Network = {
    isConnected = function() return connected end,
    runWhenConnected = function(_, callback) assert(connected); callback() end,
}
local stores = {}
local Settings = {}
function Settings:open(path)
    if not stores[path] then
        local values = {}
        stores[path] = {
            readSetting = function(_, key, default) return values[key] or default end,
            saveSetting = function(_, key, value) values[key] = value end,
            flush = function() end
        }
    end
    return stores[path]
end

local lost_reply, unreachable, nposts = false, false, 0
package.loaded["json"] = json
local Net = require("deepread_net")
function Net.request(url, credential, method, path, body, callback)
    assert(url == base)
    if method == "POST" and path == "/api/turns" then nposts = nposts + 1 end
    UIManager:scheduleIn(0, function()
        if unreachable then callback(0, {}); return end
        local status, result = rpc(method, path, credential, body)
        if lost_reply and method == "POST" and path == "/api/turns" then
            lost_reply = false
            callback(0, {})
        else
            callback(status, result)
        end
    end)
end

ButtonDialog = widget("highlight-menu")
local Input = widget("input")
function Input:onShowKeyboard() keyboard = keyboard + 1 end
function Input:getInputText() return self.input end
local dependencies = {
    ["ui/widget/container/widgetcontainer"] = Container,
    ["ui/uimanager"] = UIManager, ["ui/widget/textviewer"] = widget("answer"),
    ["ui/widget/inputdialog"] = Input, ["ui/widget/infomessage"] = widget("notice"),
    ["ui/widget/notification"] = widget("toast"),
    ["ui/elements/reader_menu_order"] = {["KOMenu:menu_buttons"] = {"navi", "tools", "main"}},
    ["ui/widget/confirmbox"] = widget("confirm"), ["ui/widget/menu"] = widget("menu"),
    ["ui/network/manager"] = Network, ["luasettings"] = Settings,
    ["datastorage"] = {getSettingsDir = function() return scratch end},
    ["ffi/sha2"] = {md5 = function() return 'fixture-checksum' end},
    ["util"] = {cleanupSelectedText = function(text) return text end},
}
local TestMenu = dependencies["ui/widget/menu"]
function TestMenu:switchItemTable(_, items) self.item_table = items end
for name, value in pairs(dependencies) do package.loaded[name] = value end
ReaderHighlight = {_highlight_buttons = {}}
ffiUtil = {orderedPairs = pairs}
logger = {dbg = function() end}
dofile(scratch .. "/readerhighlight.lua")
local pdf = arg[4] == "pdf"
local reader_ui = {
    highlight = ReaderHighlight,
    menu = {registerToMainMenu = function(self, plugin_instance) self.plugin = plugin_instance end},
    doc_settings = {readSetting = function(_, key)
        assert(key == "partial_md5_checksum")
        return "test-edition"
    end},
    toc = {getTocTitleByPage = function(_, pos)
        assert(pos == (pdf and 25 or "/body/p[2].0"))
        return "第一章"
    end},
    document = {file = pdf and "fixture.pdf" or "fixture.epub"},
    doc_props = {display_title = "合作的条件", authors = "样本作者", language = "zh-CN"},
}
function reader_ui.document:extendXPointersToSentenceSegment(first, last)
    -- KOReader stores the added terminal punctuation when saving a highlight.
    if (first == "/body/p[2].0" or first == "/body/p[2].1") and last == "/body/p[2].17" then
        return {pos0 = "/body/p[2].0", pos1 = "/body/p[2].18"}
    end
end
function ReaderHighlight:getSelectedWordContext() return "讨论的是两国合作。", "" end
function ReaderHighlight:clear() self.selected_text = nil end

local function find_button(text)
    local current = stack[#stack]
    if not current then return end
    for _, row in ipairs(current.buttons_table or current.buttons or {}) do
        for _, b in ipairs(row) do
            if b.text == text and b.enabled ~= false then return b end
        end
    end
end
local function press(text)
    local current = stack[#stack]
    for _, item in ipairs(current.item_table or {}) do
        if item.text == text then
            item.callback()
            current.close_callback()
            return
        end
    end
    local b = assert(find_button(text), "button missing: " .. text)
    b.callback()
end
local function await_button(text)
    for i = 1, 100 do
        if find_button(text) then return end
        if not tick() then break end
    end
    error("button never appeared: " .. text)
end
local function select_passage(index)
    ReaderHighlight.selected_text = {text = "条约仍在，共同行动的意愿却会改变。",
        pos0 = "/body/p[2].0", pos1 = index and "/body/p[2].18" or "/body/p[2].17"}
    if pdf then
        ReaderHighlight.selected_text.pos0 = {page=25,x=10,y=20}
        ReaderHighlight.selected_text.pos1 = {page=25,x=80,y=20}
    end
    ReaderHighlight:onShowHighlightMenu(index)
end

local meta = dofile(plugin .. "/_meta.lua")
assert(meta.fullname == L("划线深读", "DeepRead") and meta.version == "1.0.0")
local Reader = dofile(plugin .. "/main.lua")
local instance = Reader:new{ui = reader_ui}
local top = {}
instance:addToMainMenu(top)
instance:addToMainMenu(top)
assert(#require("ui/elements/reader_menu_order")["KOMenu:menu_buttons"] == 4)
assert(top.deepread_resume.text_func() == L("继续上次深读", "Resume last conversation"))
select_passage(nil)
assert(find_button(L("自己提问", "Ask DeepRead")))
press(L("展开讲讲", "Explain"))
local consent = stack[#stack]
assert(consent.kind == "confirm" and consent.ok_text == L("配对并提问", "Pair and ask"))
UIManager:close(consent)
consent.ok_callback()
stack[#stack].input = base
press(L("下一步", "Next"))
stack[#stack].input = pair_code
press(L("配对", "Pair"))
await_button(L("回原文", "Back to book"))
press(L("回原文", "Back to book"))
for _ = 1, 100 do
    if instance:lastChat().turns[1].status == "done" then break end
    assert(tick())
end
assert(not instance.active and last_notice and last_notice:find(L("深读回答已到", "Your answer is ready")))
top.deepread_resume.callback()
await_button(L("选个追问（8）", "Follow-ups (8)"))
assert(keyboard == 2, "pairing should open the keyboard only for the address and code")
keyboard = 0
assert(stack[#stack].text:find("第1轮解释。", 1, true))
assert(stack[#stack].buttons_table[1][1].text == L("模型 · reader-contract-fixture", "Model · reader-contract-fixture"))
press(L("选个追问（8）", "Follow-ups (8)"))
press("问题1辛？")
await_button(L("选个追问（2）", "Follow-ups (2)"))
assert(stack[#stack].buttons_table[1][1].text == L("模型 · Codex（型号未记录）", "Model · Codex (model not recorded)"))
lost_reply = true
press(L("选个追问（2）", "Follow-ups (2)"))
press("问题2乙？")
while lost_reply do assert(tick()) end
connected = false
assert(next(instance.outbox), "response lost; must keep pending question")
connected = true
unreachable = true
press(L("发送待发提问", "Send queued questions"))
for _ = 1, 80 do
    if stack[#stack].kind == "notice" then break end
    assert(tick())
end
assert(stack[#stack].text:find(L("未送达", "still queued")) and next(instance.outbox))
UIManager:close(stack[#stack])
unreachable = false
top.deepread_test.callback()
for _ = 1, 80 do
    if stack[#stack].kind == "notice" then break end
    assert(tick())
end
assert(stack[#stack].text:find(L("连接正常", "Connected to DeepRead")) and next(instance.outbox))
UIManager:close(stack[#stack])
top.deepread_send.callback()
for _ = 1, 80 do
    if stack[#stack].kind == "notice" then break end
    assert(tick())
end
assert(stack[#stack].text:find(L("已送达", "delivered")) and not next(instance.outbox))
UIManager:close(stack[#stack])
await_button(L("选个追问（8）", "Follow-ups (8)"))
assert(nposts == 3, "recovery posted the lost question twice")
press(L("回原文", "Back to book"))
assert(#stack == 0, "a dialog still covers the reading page")
if not pdf then
    local saved = "/body/p[2].0\n/body/p[2].18"
    instance.threads.other = {selection = {book_id = "test-edition", anchor = "/body/p[2].1\n/body/p[2].17"}}
    assert(not instance:findThread("test-edition", saved, 2), "ambiguous saved highlights require a separate thread")
    instance.threads.exact = {selection = {book_id = "test-edition", anchor = saved}}
    assert(instance:findThread("test-edition", saved, 2) == instance.threads.exact, "an exact match has priority")
    instance.threads.other, instance.threads.exact = nil, nil
    assert(not instance:findThread("test-edition", saved, nil), "new selections require exact endpoints")
    assert(not instance:findThread("test-edition", "/body/p[3].0\n/body/p[3].18", 2), "adjacent same text must remain distinct")
end
select_passage(1)
assert(not find_button(L("自己提问", "Ask DeepRead")))
press(L("继续聊", "Continue"))
await_button(L("选个追问（8）", "Follow-ups (8)"))
assert(nposts == 3 and keyboard == 0)
press(L("回原文", "Back to book"))
connected = false
local reopened = Reader:new{ui = reader_ui}
instance = reopened
local reopened_top = {}
instance:addToMainMenu(reopened_top)
reopened_top.deepread_resume.callback()
await_button(L("选个追问（8）", "Follow-ups (8)"))
press(L("换个讲法", "Rephrase"))
assert(next(instance.outbox), "offline question missing")
assert(nposts == 3)
connected = true
instance:onNetworkConnected()
await_button(L("选个追问（8）", "Follow-ups (8)"))
assert(nposts == 4)
press(L("回原文", "Back to book"))
assert(#stack == 0 and keyboard == 0)


-- The cached menu is interactive before the first network callback, even when offline.
while tick() do end
local current = instance:lastChat()
local now = os.time()
local mixed = {id = "mixed", selection = {book_id = "test-edition", chapter = "测试章", quote = "最新选段"},
    turns = {{id = "good", mode = "explain", answer = "上次有效回答", status = "done", created_at = now + 1},
        {id = "bad", question = "下一问", status = "error", error = "服务失败", created_at = now + 2}}}
instance.threads.mixed = mixed
instance.threads.failed = {id = "failed", selection = {book_id = "test-edition", quote = "旧选段"},
    turns = {{id = "failed-turn", status = "error", created_at = 1}}, updated_at = now + 30}
instance.threads.another = {id = "another", selection = {book_id = "other-book", quote = "别的书"}, turns = {}}
reopened_top.deepread_book.callback()
local menu = stack[#stack]
assert(menu and menu.kind == "menu", "book list must open before the network reply")
assert(#menu.item_table == 3)
assert(menu.item_table[1].id == "mixed" and menu.item_table[1].text:find(L("已答 1 · 失败 1", "Answered 1 · Failed 1")))
assert(menu.item_table[2].id == current.id and menu.item_table[2].text:find(L("已答 4", "Answered 4")))
assert(menu.item_table[3].id == "failed" and menu.item_table[3].text:find(L("失败 1", "Failed 1")))
connected = false
press(menu.item_table[1].text)
assert(stack[#stack].text:find("上次有效回答") and instance.visibleTurn == "good")
press(L("历次问答", "History"))
assert(stack[#stack].item_table[1].text:find(L("失败", "Failed")) and stack[#stack].item_table[2].text:find(L("已答", "Answered")))
press(stack[#stack].item_table[1].text)
assert(stack[#stack].text:find("服务失败"))
press(L("回原文", "Back to book"))
while tick() do end
assert(#stack == 0, "late index callback reopened the dismissed list")

-- A fresh device sees the status from the index without fetching any thread details.
connected = true
instance.threads, instance.cursors = {}, {}
reopened_top.deepread_book.callback()
menu = stack[#stack]
assert(menu.item_table[1].text:find(L("正在同步", "Syncing")))
while tick() do end
assert(stack[#stack] == menu and #menu.item_table == 1 and menu.item_table[1].text:find(L("已答 4", "Answered 4")))
assert(#instance.threads[current.id].turns == 0)
menu.close_callback()

-- Fixed-layout documents use page coordinates instead of EPUB XPointers.
connected = false
reader_ui.document.file = "fixture.pdf"
reader_ui.toc.getTocTitleByPage = function(_, page)
    assert(page == 25)
    return "Japan"
end
local function select_pdf(index, x)
    ReaderHighlight.selected_text = {text = "Japan", pos0 = {page=25,x=x or 10.5,y=20},
        pos1 = {page=25,x=72,y=20}}
    ReaderHighlight:onShowHighlightMenu(index)
end
select_pdf(nil)
press(L("展开讲讲", "Explain"))
local _, queued = next(instance.outbox)
assert(queued.selection.quote == "Japan" and queued.selection.chapter == "Japan")
assert(queued.selection.anchor == "page:25:10.500:20.000/25:72.000:20.000")
press(L("回原文", "Back to book"))
select_pdf(1)
assert(find_button(L("继续聊", "Continue")))

UIManager:close(ReaderHighlight.highlight_dialog)
ReaderHighlight:clear()

local function choose(key, text)
    for _, option in ipairs(reopened_top["deepread_" .. key].sub_item_table) do
        if option.text_func() == text then
            option.callback()
            assert(option.checked_func())
            return
        end
    end
    error("Missing setting " .. text)
end

choose("ui_language", "English")
assert(reopened_top.deepread_pair.text_func() == "Pair device")
choose("answer_language", "Match book")
choose("reading_mode", "Science")
select_pdf(nil, 20)
press("Ask DeepRead")
press("Cancel")
assert(instance:lastChat().selection.anchor == queued.selection.anchor)
connected = true
select_pdf(nil, 20)
press("Ask DeepRead")
stack[#stack].input = "What changed?"
press("Send")
local custom = instance:lastChat()
assert(custom.turns[1].mode == "ask" and custom.turns[1].question == "What changed?")
assert(not custom.turns[1].parent_id and custom.selection.ui_language == "en")
assert(custom.selection.reading_mode == "science" and custom.selection.answer_language == "zh")
await_button("Follow-ups (2)")
assert(stack[#stack].text:find("公路", 1, true))
press("Back to book")
connected = false
reader_ui.doc_props.language = "es-MX"
select_pdf(nil, 21)
press("Explain")
assert(instance:lastChat().selection.answer_language == "en")
press("Back to book")
choose("answer_language", "简体中文")
choose("reading_mode", "Literature")
instance = Reader:new{ui = reader_ui}
reopened_top = {}
instance:addToMainMenu(reopened_top)
select_pdf(nil, 22)
press("Explain")
assert(instance:lastChat().selection.answer_language == "zh" and instance:lastChat().selection.reading_mode == "literature")
press("Back to book")
choose("ui_language", "简体中文")
choose("reading_mode", "历史")
choose("answer_language", "English")
select_pdf(nil, 23)
press("展开讲讲")
assert(instance:lastChat().selection.answer_language == "en" and instance:lastChat().selection.reading_mode == "history")
press("回原文")
choose("ui_language", "跟随 KOReader")
assert(reopened_top.deepread_resume.text_func() == L("继续上次深读", "Resume last conversation"))
