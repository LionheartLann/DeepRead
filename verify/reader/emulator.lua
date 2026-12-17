-- Loaded from an isolated KOReader home as a late startup patch.
local UI = require("ui/uimanager")
local Screen = require("device").screen
local Geom = require("ui/geometry")
local ReaderUI = require("apps/reader/readerui")
local steps = {}
local current = 1
local deadline = os.time() + tonumber(os.getenv("DEEPREAD_TIMEOUT"))
local function L(zh, en)
    return os.getenv("DEEPREAD_LANGUAGE") == "en" and en or zh
end
local original_position

local function button(widget, label)
    if not widget then return end
    if widget.text == label and widget.onTapSelectButton then return widget end
    for _, child in ipairs(widget) do
        if type(child) == "table" then
            local match = button(child, label)
            if match then return match end
        end
    end
end

local function press(widget, label)
    local target = assert(button(widget, label), "Missing button " .. label)
    assert(target.enabled, "Disabled button " .. label)
    print("Pressed", label)
    target:onTapSelectButton()
end

local function screenshot(name)
    UI:forceRePaint()
    Screen:shot(os.getenv("DEEPREAD_SHOTS") .. "/" .. name .. ".png")
end

local function input(title, value, label)
    for i = #UI._window_stack, 1, -1 do
        local dialog = UI._window_stack[i].widget
        if dialog.title == title and dialog.setInputText then
            dialog:setInputText(value)
            press(dialog, label)
            return true
        end
    end
end

local function findWord(doc, start, term)
    for y = start, math.min(600, Screen:getHeight() - 40), 12 do
        for x = 8, Screen:getWidth() - 10, 12 do
            local hit = doc:getWordFromPosition({x = x, y = y}, true)
            if hit and hit.word and hit.word:gsub("[.,]$", "") == term then
                local box = hit.sbox
                return {pos = Geom:new{x = box.x + math.floor(box.w / 2), y = box.y + math.floor(box.h / 2)}}
            end
        end
    end
    error("Could not locate sample book's character " .. term)
end

steps[1] = function(reader)
    original_position = reader.document:getXPointer()
    G_reader_settings:saveSetting("flash_ui", false)
    screenshot("reading")
    local first_line = findWord(reader.document, 10, L("条", "treaty")).pos.y
    local start = findWord(reader.document, first_line, L("条", "The"))
    local finish = findWord(reader.document, start.pos.y - 12, L("变", "changed"))
    reader.highlight:onHold(nil, start)
    reader.highlight:onHoldPan(nil, finish)
    reader.highlight:onHoldRelease(nil, finish)
    local text = reader.highlight.selected_text.text
    assert(text == L("条约仍在，共同行动的意愿却会改变", "The treaty stood, but the will to act together changed"),
        "Unexpected selected text " .. text)
    print("Selected", text)
    return true
end

steps[2] = function(_, widget)
    if not button(widget, L("展开讲讲", "Explain")) then return end
    screenshot("highlight-menu")
    press(widget, L("展开讲讲", "Explain"))
    return true
end

steps[3] = function(_, widget)
    if not button(widget, L("配对并提问", "Pair and ask")) then return end
    press(widget, L("配对并提问", "Pair and ask"))
    return true
end

steps[4] = function()
    return input(L("个人服务地址（含 http:// 或 https://）", "Server address including http:// or https://"), os.getenv("DEEPREAD_URL"), L("下一步", "Next"))
end

steps[5] = function()
    return input(L("在服务管理页生成的配对码", "Pairing code from the DeepRead dashboard"), os.getenv("DEEPREAD_PAIR"), L("配对", "Pair"))
end

local function completedTurn(reader, count)
    local plugin = reader.deepread
    local chat = plugin.active and plugin.threads[plugin.active]
    if not chat or #chat.turns ~= count then return end
    local turn = chat.turns[count]
    assert(turn.status ~= "error" and turn.status ~= "rejected", turn.error)
    if turn.status == "done" then return turn end
end

local function follow(count, name)
    local expected_question
    return function(reader, widget)
        local turn = completedTurn(reader, count)
        if turn then
            if not expected_question then
                assert(button(widget, L("模型 · ", "Model · ") .. turn.model), "Missing answer model footer")
                screenshot(name)
                expected_question = assert(turn.followups[#turn.followups], "Missing followup")
                press(widget, L("选个追问（%d）", "Follow-ups (%d)"):format(#turn.followups))
                return
            end
            if not widget.item_group then return end
            if widget.page < widget.page_num then
                if widget.page == 1 then screenshot(name .. "-first-choices") end
                widget:onSwipe(nil, {direction = "north"})
                return
            end
            screenshot(name .. "-choices")
            for _, row in ipairs(widget.item_group) do
                if row.entry and row.entry.text == expected_question then
                    local box = assert(row[1].dimen)
                    row:onTapSelect(nil, {pos = {x = box.x + 10, y = box.y + 10}})
                    local plugin = reader.deepread
                    local next_turn = plugin.threads[plugin.active].turns[count + 1]
                    assert(next_turn.question == expected_question and next_turn.parent_id == turn.id)
                    return true
                end
            end
            error("Last question missing from displayed menu page")
        end
    end
end

local initial_thread
steps[6] = function(reader, widget)
    if not reader.deepread.active or not button(widget, L("回原文", "Back to book")) then return end
    screenshot("submitted")
    initial_thread = reader.deepread.active
    press(widget, L("回原文", "Back to book"))
    return true
end

steps[7] = function(reader, widget)
    assert(not reader.deepread.active)
    local turn = reader.deepread.threads[initial_thread].turns[1]
    assert(turn.status ~= "error" and turn.status ~= "rejected", turn.error)
    if turn.status ~= "done" then return end
    if not steps.notified then
        screenshot("answer-ready")
        steps.notified = true
    end
    if widget ~= reader then return end
    reader.menu:onShowMenu()
    local menu = reader.menu.menu_container[1]
    for n, tab in ipairs(menu.tab_item_table) do
        if tab.id == "deepread" then
            assert(tab.icon == "book.opened")
            menu.bar.icon_widgets[n].callback()
            return true
        end
    end
    error("DeepRead missing from reader top menu")
end

steps[8] = function(reader)
    local menu = reader.menu.menu_container[1]
    screenshot("reading-menu")
    for _, row in ipairs(menu.item_group) do
        if row.item and row.item.id == "deepread_resume" then
            row:onTapSelect()
            assert(reader.deepread.active == initial_thread)
            return true
        end
    end
    error("Resume action missing from displayed top tab")
end

steps[9] = follow(1, "first-answer")
steps[10] = follow(2, "followup")
steps[11] = function(reader, widget)
    if completedTurn(reader, 3) then
        screenshot("third-answer")
        press(widget, L("回原文", "Back to book"))
        return true
    end
end

steps[12] = function(reader, widget)
    assert(reader.document:getXPointer() == original_position, "Reading position changed")
    assert(widget == reader, "Reading page is covered")
    screenshot("back-to-book")
    print("DEEPREAD_FLOW_OK")
    return true
end

local function tick()
    local ok, result = xpcall(function()
        assert(os.time() < deadline, "Timed out on step " .. tostring(current))
        local reader = assert(ReaderUI.instance, "No active document")
        return steps[current](reader, UI:getTopmostVisibleWidget())
    end, debug.traceback)
    if not ok then print("DEEPREAD_FLOW_FAILED", result); UI:quit(); return end
    if result then current = current + 1 end
    if current <= #steps then UI:scheduleIn(0.25, tick) else UI:quit() end
end
UI:scheduleIn(5, tick)
