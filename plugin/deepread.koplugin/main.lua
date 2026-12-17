local WidgetContainer = require("ui/widget/container/widgetcontainer")
local UI = require("ui/uimanager")
local TextViewer = require("ui/widget/textviewer")
local InputDialog = require("ui/widget/inputdialog")
local InfoMessage = require("ui/widget/infomessage")
local Notification = require("ui/widget/notification")
local ConfirmBox = require("ui/widget/confirmbox")
local Menu = require("ui/widget/menu")
local Network = require("ui/network/manager")
local Settings = require("luasettings")
local DataStorage = require("datastorage")
local md5 = require("ffi/sha2").md5
local util = require("util")
local Net = require("deepread_net")
local Cache = require("deepread_cache")
local I18n = require("deepread_i18n")

local Reader = WidgetContainer:extend{name = "deepread", is_doc_only = true}

local function note(message)
    UI:show(InfoMessage:new{text = message})
end

local function short(value, bytes)
    value = tostring(value or "")
    if #value <= bytes then return value end
    -- Cut at a UTF-8 boundary so a Chinese excerpt remains valid.
    local boundary = bytes + 1
    while boundary > 1 and value:byte(boundary) >= 128 and value:byte(boundary) < 192 do
        boundary = boundary - 1
    end
    return value:sub(1, boundary - 1) .. "…"
end

local function uuid()
    local file = io.open("/dev/urandom", "rb")
    if file then
        local bytes = file:read(16)
        file:close()
        if bytes and #bytes == 16 then return (bytes:gsub(".", function(c) return string.format("%02x", c:byte()) end)) end
    end
    return require("random").uuid()
end

function Reader:input(title, initial, action, callback)
    local dialog
    dialog = InputDialog:new{
        title = title, input = initial or "", allow_newline = false,
        buttons = {{{
            text = self.strings.cancel, callback = function() UI:close(dialog) end,
        }, {
            text = action, is_enter_default = true, callback = function()
                local value = dialog:getInputText():match("^%s*(.-)%s*$")
                if value == "" then return end
                UI:close(dialog)
                callback(value)
            end,
        }}},
    }
    UI:show(dialog)
    dialog:onShowKeyboard()
end

function Reader:pick(title, items, options)
    if #items == 0 then note(self.strings.empty); return end
    local menu
    options = options or {}
    options.title, options.item_table = title, items
    options.close_callback = function() UI:close(menu) end
    menu = Menu:new(options)
    UI:show(menu)
end

local function scrollQuestions(menu, arg, gesture)
    if gesture.direction == "north" then
        if menu.page < menu.page_num then menu:onNextPage() end
    elseif gesture.direction == "south" then
        if menu.page > 1 then menu:onPrevPage() end
    else
        return Menu.onSwipe(menu, arg, gesture)
    end
    return true
end

function Reader:openCache(base)
    self.settings = Settings:open(DataStorage:getSettingsDir() .. "/deepread-" .. md5(base or "") .. ".lua")
    self.threads = self.settings:readSetting("threads", {})
    self.outbox = self.settings:readSetting("outbox", {})
    self.cursors = self.settings:readSetting("cursors", {})
    self.recent = self.settings:readSetting("recent_by_book", {})
    self.polls = {}
    self.inflight = {}
    self.savedAnchors = {}
    self.draining = nil
    self.indexWaiters = nil
end

function Reader:save()
    self.settings:saveSetting("recent_by_book", self.recent)
    self.settings:saveSetting("threads", self.threads)
    self.settings:saveSetting("outbox", self.outbox)
    self.settings:saveSetting("cursors", self.cursors)
    self.settings:flush()
    if self.bookMenu then self:updateBookMenu() end
end

function Reader:init()
    if not self.ui.highlight or not self.ui.document then return end
    self.config = Settings:open(DataStorage:getSettingsDir() .. "/deepread-device.lua")
    self.ui_language = I18n.interface(self.config)
    self.strings = I18n[self.ui_language]
    self.base = self.config:readSetting("base")
    self.token = self.config:readSetting("token")
    self:openCache(self.base)
    self.ui.highlight:addToHighlightDialog("13_deepread", function(highlight, saved_index)
        local selected = highlight.selected_text or {}
        local anchor = Cache.position(selected)
        local existing = anchor and self:findThread(self:bookID(), anchor, saved_index)
        return {
            text = existing and self.strings.resume or self.strings.explain,
            enabled = anchor ~= nil,
            callback = function() self:explain(highlight, saved_index) end,
        }
    end)
    self.ui.highlight:addToHighlightDialog("13_deepread_ask", function(highlight, saved_index)
        return {
            text = self.strings.custom,
            show_in_highlight_dialog_func = function()
                local anchor = Cache.position(highlight.selected_text or {})
                return anchor and not self:findThread(self:bookID(), anchor, saved_index)
            end,
            callback = function() self:explain(highlight, saved_index, true) end,
        }
    end)
    self.ui.menu:registerToMainMenu(self)
end

local preferences = {
    {key = "ui_language", values = {"auto", "en", "zh"}},
    {key = "answer_language", values = {"ui", "book", "en", "zh"}},
    {key = "reading_mode", values = {"default", "history", "science", "literature"}},
}

function Reader:preferenceMenu(setting)
    local key = setting.key
    local choices = {}
    for _, value in ipairs(setting.values) do
        choices[#choices + 1] = {
            text_func = function() return self.strings[value] end,
            checked_func = function() return self.config:readSetting(key, setting.values[1]) == value end,
            callback = function()
                self.config:saveSetting(key, value)
                self.config:flush()
                if key == "ui_language" then
                    self.ui_language = I18n.interface(self.config)
                    self.strings = I18n[self.ui_language]
                end
            end,
        }
    end
    return {text_func = function() return self.strings[key] end, sub_item_table = choices}
end

function Reader:addToMainMenu(items)
    local order = require("ui/elements/reader_menu_order")
    local tabs = order["KOMenu:menu_buttons"]
    local present = false
    for _, id in ipairs(tabs) do if id == "deepread" then present = true; break end end
    if not present then table.insert(tabs, "deepread") end
    order.deepread = order.deepread or {
        "deepread_resume", "deepread_book", "deepread_send", "deepread_test", "deepread_pair",
        "deepread_ui_language", "deepread_answer_language", "deepread_reading_mode",
    }
    for _, setting in ipairs(preferences) do
        items["deepread_" .. setting.key] = self:preferenceMenu(setting)
    end
    items.deepread = {icon = "book.opened", text_func = function() return self.strings.name end}
    items.deepread_resume = {text_func = function() return self.strings.last end, callback = function() self:resumeChat() end}
    items.deepread_book = {text_func = function() return self.strings.all end, callback = function() self:bookChats() end}
    items.deepread_send = {text_func = function() return self.strings.outbox end, callback = function() self:sendWaiting() end}
    items.deepread_test = {text_func = function() return self.strings.test end, callback = function()
        if not self.token then note(self.strings.unpaired); return end
        Network:runWhenConnected(function()
            if self.closed then return end
            UI:show(Notification:new{text = self.strings.testing})
            self:api("GET", "/api/threads", nil, function(status, result)
                if status == 200 and type(result.threads) == "table" then
                    note(self.strings.paired)
                elseif status == 401 then
                    note(self.strings.expired)
                elseif status == 0 then
                    note(self.strings[result.connection_error] or self.strings.network)
                else
                    note(self.strings.http:format(status))
                end
            end)
        end)
    end}
    items.deepread_pair = {text_func = function() return self.strings.pair_device end, callback = function() self:pair() end}
end

function Reader:lastChat()
    local book = self:bookID()
    local recent = self.threads[self.recent[book]]
    if recent and recent.selection.book_id == book then return recent end
    recent = nil
    for _, t in pairs(self.threads) do
        if t.selection.book_id == book and (not recent or (t.updated_at or 0) > (recent.updated_at or 0)) then
            recent = t
        end
    end
    return recent
end

function Reader:resumeChat()
    local cached = self:lastChat()
    if cached then self:openThread(cached); return end
    self:syncIndex(function(ok)
        local t = self:lastChat()
        if t then self:openThread(t)
        elseif ok then note(self.strings.empty_book)
        else note(self.strings.no_cache) end
    end)
end

function Reader:bookID()
    return self.ui.doc_settings:readSetting("partial_md5_checksum")
        or util.partialMD5(self.ui.document.file)
end

function Reader:pair(after)
    self:input(self.strings.address, self.base, self.strings.next, function(base)
        base = base:gsub("/+$", "")
        if not Net.validBase(base) then note(self.strings.invalid); return end
        self:input(self.strings.code, "", self.strings.pair, function(code)
            Network:runWhenConnected(function()
                Net.request(base, nil, "POST", "/api/pair", {code = code}, function(status, body)
                    if self.closed then return end
                    if status ~= 200 or type(body.token) ~= "string" then
                        note(status == 401 and self.strings.invalid_code
                            or self.strings[body.connection_error] or self.strings.pair_error)
                        return
                    end
                    self.base, self.token = base, body.token
                    self.config:saveSetting("base", base)
                    self.config:saveSetting("token", self.token)
                    self.config:flush()
                    self:openCache(base)
                    if after then after() else note(self.strings.paired_tip) end
                    self:drain()
                end)
            end)
        end)
    end)
end

function Reader:api(method, path, data, cb)
    local token = self.token
    if not token then cb(401, {}); return end
    Net.request(self.base, token, method, path, data, function(status, result)
        if self.closed or self.token ~= token then return end
        cb(status, result)
    end)
end

function Reader:findThread(book_id, anchor, saved_index)
    local exact = Cache.find(self.threads, book_id, anchor)
    local doc = self.ui.document
    if exact or anchor:match("^page:") or not saved_index or not doc.extendXPointersToSentenceSegment then return exact end

    -- saveHighlight(true) can expand a temporary selection to its whole sentence.
    -- Only a unique match to both saved endpoints owns the old conversation.
    local match
    for _, thread in pairs(self.threads) do
        if thread.selection.book_id == book_id then
            local original = thread.selection.anchor
            local alias = self.savedAnchors[original]
            if alias == nil then
                local start_pos, end_pos = original:match("^([^\n]+)\n([^\n]+)$")
                local ok, extended
                if start_pos then
                    ok, extended = pcall(doc.extendXPointersToSentenceSegment, doc, start_pos, end_pos)
                end
                alias = ok and type(extended) == "table" and Cache.position(extended) or false
                self.savedAnchors[original] = alias
            end
            if alias == anchor then
                if match then return nil end
                match = thread
            end
        end
    end
    return match
end

function Reader:explain(highlight, saved_index, custom)
    highlight:highlightFromHoldPos()
    local selected = highlight.selected_text or {}
    local anchor, page = Cache.position(selected)
    local book_id = self:bookID()
    if not anchor or not book_id or not selected.text or selected.text == "" then
        note(self.strings.select)
        return
    end
    local props = self.ui.doc_props or {}
    local before = highlight:getSelectedWordContext(36)
    local quote = util.cleanupSelectedText(selected.text)
    local language = type(props.language) == "string" and short(props.language, 60) or ""
    local selection = {
        language = language, ui_language = self.ui_language,
        answer_language = I18n.answer(self.config:readSetting("answer_language"), self.ui_language, language),
        reading_mode = self.config:readSetting("reading_mode", "default"),
        anchor = anchor, book_id = book_id, title = props.display_title or props.title or "",
        author = type(props.authors) == "table" and table.concat(props.authors, self.ui_language == "zh" and "、" or ", ") or props.authors or "",
        chapter = self.ui.toc:getTocTitleByPage(page or selected.pos0) or "",
        quote = quote, context = type(before) == "string" and short(before, 3000) or "",
    }
    highlight:onClose()
    local function open()
        local thread = self:findThread(book_id, anchor, saved_index)
        if thread then self:openThread(thread); return end
        local function start(question)
            thread = {id = uuid(), selection = selection, turns = {}, updated_at = os.time()}
            self.threads[thread.id] = thread
            self:send(thread, question, custom and "ask" or "explain")
        end
        if custom then self:input(self.strings.custom_title, "", self.strings.send, start)
        else start(I18n[selection.answer_language].explain_prompt) end
    end
    if self.token then open(); return end
    UI:show(ConfirmBox:new{
        text = self.strings.consent,
        ok_text = self.strings.consent_button, ok_callback = function() self:pair(open) end,
    })
end

function Reader:send(thread, question, mode, parent)
    local id = uuid()
    local payload = {id = id, thread_id = thread.id, parent_id = parent, mode = mode, question = question}
    if not parent then payload.selection = thread.selection end
    self.recent[thread.selection.book_id] = thread.id
    self.outbox[id] = payload
    Cache.put(thread, {id = id, thread_id = thread.id, parent_id = parent, mode = mode,
        question = question, status = "local", created_at = os.time()})
    thread.updated_at = os.time()
    self:save()
    self:render(thread)
    if Network:isConnected() then self:deliver(id, false) end
end

function Reader:forget(tid)
    local t = self.threads[tid]
    if t and self.recent[t.selection.book_id] == tid then self.recent[t.selection.book_id] = nil end
    Cache.remove(self.threads, self.outbox, tid)
    self:save()
    if self.active == tid then self:closePanel(); note(self.strings.removed) end
end

function Reader:deliver(id, replay, after)
    local payload = self.outbox[id]
    if not payload then if after then after() end; return end
    if self.inflight[id] then
        if after then table.insert(self.inflight[id], after) end
        return
    end
    self.inflight[id] = after and {after} or {}
    local function finished(status, turn)
        local callbacks = self.inflight[id] or {}
        self.inflight[id] = nil
        local t = self.threads[payload.thread_id]
        if not t then
            for _, cb in ipairs(callbacks) do cb(status) end
            return
        end
        if status == 410 then
            self:forget(t.id)
        elseif (status == 200 or status == 201 or status == 202) and turn.id == id then
            self.outbox[id] = nil
            Cache.put(t, turn)
            t.updated_at = os.time()
            self:save()
            if self.active == t.id then self:render(t) else self:watchTurn(t, turn) end
        elseif status == 400 or status == 409 then
            self.outbox[id] = nil
            Cache.put(t, {id = id, thread_id = t.id, question = payload.question,
                parent_id = payload.parent_id, status = "rejected", error = turn.error or self.strings.rejected})
            self:save()
            if self.active == t.id then self:render(t) end
        elseif self.active == t.id then
            self:render(t, nil, status == 401 and self.strings.expired or self.strings.failed)
        end
        for _, cb in ipairs(callbacks) do cb(status) end
    end
    local function post()
        self:api("POST", "/api/turns", payload, finished)
    end
    if replay then
        self:api("GET", "/api/turns/" .. id, nil, function(status, turn)
            if status == 404 then post() else finished(status, turn) end
        end)
    else post() end
end

function Reader:drain(after)
    if not self.token or self.closed or not Network:isConnected() then if after then after(0) end; return end
    if self.draining then
        if after then table.insert(self.draining, after) end
        return
    end
    local ids, failure = {}, nil
    for id in pairs(self.outbox) do ids[#ids + 1] = id end
    self.draining = after and {after} or {}
    local function nextOne(code)
        if code and (code < 200 or code >= 300) then failure = code end
        local id = table.remove(ids)
        if id and not self.closed and Network:isConnected() then self:deliver(id, true, nextOne)
        else
            local callbacks = self.draining
            self.draining = nil
            for _, cb in ipairs(callbacks) do cb(failure) end
        end
    end
    nextOne()
end

function Reader:sendWaiting()
    if not next(self.outbox) then note(self.strings.nothing); return end
    if not self.token then self:pair(); return end
    if not Network:isConnected() then UI:show(Notification:new{text = self.strings.saved}) end
    Network:runWhenConnected(function()
        if self.closed then return end
        UI:show(Notification:new{text = self.strings.checking})
        self:drain(function(code)
            if code == 401 or code == 403 then note(self.strings.expired)
            elseif next(self.outbox) then note(self.strings.unsent)
            elseif code then note(self.strings.refused)
            else note(self.strings.sent) end
        end)
    end)
end

function Reader:onNetworkConnected()
    if not self.settings then return end
    self:drain()
    self:syncIndex()
    local recent = self:lastChat()
    if recent then self:watchTurn(recent, recent.turns[#recent.turns]) end
end

function Reader:onReaderReady()
    if self.settings and self.token and Network:isConnected() then self:onNetworkConnected() end
end

function Reader:onResume()
    if self.settings and self.token and Network:isConnected() then
        self:onNetworkConnected()
        if self.active then self:refresh(self.active) end
    end
end

function Reader:syncIndex(after)
    if not self.token or not Network:isConnected() then if after then after(false) end; return end
    if self.indexWaiters then
        if after then self.indexWaiters[#self.indexWaiters + 1] = after end
        return
    end
    self.indexWaiters = after and {after} or {}
    local book = self:bookID()
    local function finish(ok)
        local callbacks = self.indexWaiters or {}
        self.indexWaiters = nil
        for _, cb in ipairs(callbacks) do cb(ok) end
    end
    local function snapshot()
        self:api("GET", "/api/threads", nil, function(status, result)
            if status == 200 and type(result.threads) == "table" then
                local seen = {}
                for _, summary in ipairs(result.threads) do
                    seen[summary.id] = true
                    if summary.selection and summary.selection.book_id == book then
                        if not self.threads[summary.id] then
                            summary.turns = {}
                            self.threads[summary.id] = summary
                        end
                        local thread = self.threads[summary.id]
                        thread.updated_at, thread.seq = summary.updated_at, summary.seq
                        thread.turn_counts, thread.last_question_at = summary.turn_counts, summary.last_question_at
                    end
                end
                for id, t in pairs(self.threads) do
                    if t.selection.book_id == book and not seen[id] then
                        local missing_id = id
                        self:api("GET", "/api/threads/" .. missing_id, nil, function(code)
                            if code == 410 then self:forget(missing_id) end
                        end)
                    end
                end
                self.cursors[book] = result.cursor
                self:save()
            end
            finish(status == 200 and type(result.threads) == "table")
        end)
    end
    local cursor = self.cursors[book]
    if cursor then
        for _, t in pairs(self.threads) do
            if t.selection.book_id == book and not t.turn_counts then snapshot(); return end
        end
    end
    if not cursor then snapshot(); return end
    self:api("GET", "/api/changes?since=" .. cursor, nil, function(status, result)
        if status ~= 200 or type(result.changes) ~= "table" then finish(false); return end
        local needs_index = result.more
        for _, change in ipairs(result.changes) do
            if change.deleted then
                if self.threads[change.thread_id] then self:forget(change.thread_id) end
            else
                needs_index = true
            end
        end
        if needs_index then snapshot(); return end
        if result.cursor ~= cursor then self.cursors[book] = result.cursor; self:save() end
        finish(true)
    end)
end

function Reader:bookItems(book, empty_message)
    local items = {}
    for id, t in pairs(self.threads) do
        if t.selection.book_id == book then
            local status, latest = Cache.bookRow(t, self.strings)
            items[#items + 1] = {id = id, latest = latest, seq = t.seq or 0,
                text = status .. "　" .. short(t.selection.quote, 96),
                callback = function()
                    local thread = self.threads[id]
                    if thread then self:openThread(thread, true) end
                end}
        end
    end
    table.sort(items, function(a, b)
        if a.latest ~= b.latest then return a.latest > b.latest end
        if a.seq ~= b.seq then return a.seq > b.seq end
        return a.id > b.id
    end)
    if #items == 0 then items[1] = {text = empty_message, select_enabled = false} end
    return items
end

function Reader:updateBookMenu()
    local menu = self.bookMenu
    local items = self:bookItems(menu.book, menu.empty_message)
    local old = menu.item_table
    if #items == #old then
        local changed = false
        for i, item in ipairs(items) do
            if item.id ~= old[i].id or item.text ~= old[i].text then changed = true; break end
        end
        if not changed then return end
    end
    local first = menu.page and menu.page > 1 and old[(menu.page - 1) * menu.perpage + 1]
    menu:switchItemTable(nil, items, nil, first and first.id and {id = first.id} or nil)
end

function Reader:bookChats()
    local book = self:bookID()
    local loading = self.token and Network:isConnected()
    local message = loading and self.strings.sync or self.strings.no_local
    local menu
    menu = Menu:new{
        title = self.strings.all, book = book, empty_message = message, items_per_page = 5,
        multilines_forced = true, item_table = self:bookItems(book, message),
        close_callback = function()
            if self.bookMenu == menu then self.bookMenu = nil end
            UI:close(menu)
        end,
    }
    self.bookMenu = menu
    UI:show(menu)
    if loading then
        self:syncIndex(function(ok)
            if self.bookMenu ~= menu then return end
            menu.empty_message = ok and self.strings.empty_book or self.strings.sync_error
            self:updateBookMenu()
        end)
    end
end

function Reader:openThread(t, prefer_answer)
    if self.recent[t.selection.book_id] ~= t.id then
        self.recent[t.selection.book_id] = t.id
        self:save()
    end
    self:render(t, prefer_answer and Cache.answerIndex(t) or nil)
    if Network:isConnected() and self.token then
        self:drain()
        self:refresh(t.id, prefer_answer)
    end
end

function Reader:refresh(tid, prefer_answer)
    if self.loading == tid then return end
    self.loading = tid
    self:api("GET", "/api/threads/" .. tid, nil, function(status, remote)
        if self.loading == tid then self.loading = nil end
        if status == 410 then self:forget(tid); return end
        if status ~= 200 or remote.id ~= tid or type(remote.turns) ~= "table" then
            if self.active == tid and (status == 0 or status >= 500) then
                local t = self.threads[tid]
                if t and #t.turns == 0 then self:render(t, nil, self.strings.fetch_error)
                elseif t then self:watchTurn(t, t.turns[#t.turns], 5) end
            end
            if self.active == tid and (status == 401 or status == 403) then note(self.strings.expired) end
            return
        end
        local previous = self.threads[tid]
        local old = previous and previous.turns[#previous.turns]
        local previous_choice = prefer_answer and previous and previous.turns[Cache.answerIndex(previous)] or old
        local t = Cache.merge(remote, previous, self.outbox)
        self.threads[tid] = t
        self:save()
        local last = t.turns[#t.turns]
        if self.active == tid and last then
            local index = prefer_answer and Cache.answerIndex(t) or nil
            local choice = t.turns[index] or last
            if not old or old.id ~= last.id or old.status ~= last.status
                    or (previous_choice and previous_choice.id == self.visibleTurn and choice.id ~= self.visibleTurn) then
                self:render(t, index)
            end
            self:watchTurn(t, last)
        end
    end)
end

function Reader:watchTurn(t, turn, delay)
    if self.closed or not turn or (turn.status ~= "running" and turn.status ~= "pending") then return end
    local id, tid = turn.id, t.id
    if self.polls[id] then return end
    local function poll()
        if self.closed or self.polls[id] ~= poll then return end
        if not self.threads[tid] or not Network:isConnected() then self.polls[id] = nil; return end
        self:api("GET", "/api/turns/" .. id .. "?wait=4", nil, function(status, fresh)
            if self.polls[id] ~= poll then return end
            self.polls[id] = nil
            local thread = self.threads[tid]
            if not thread then return end
            if status == 404 or status == 410 then self:refresh(tid); return end
            if status ~= 200 or fresh.id ~= id then
                if status == 0 or status >= 500 then self:watchTurn(thread, turn, math.min((delay or 2) * 2, 30))
                elseif self.active == tid and (status == 401 or status == 403) then note(self.strings.expired) end
                return
            end
            if fresh.status ~= turn.status or fresh.retry_count ~= turn.retry_count then
                Cache.put(thread, fresh)
                self:save()
                if self.active == tid and self.visibleTurn == id then self:render(thread)
                elseif not self.active and fresh.status == "done" then
                    UI:show(Notification:new{text = self.strings.ready})
                end
            end
            self:watchTurn(thread, fresh)
        end)
    end
    self.polls[id] = poll
    UI:scheduleIn(delay or 0.5, poll)
end

function Reader:closePanel()
    self.active, self.visibleTurn = nil, nil
    if self.viewer then UI:close(self.viewer); self.viewer = nil end
end

function Reader:render(t, index, message)
    self:closePanel()
    self.active = t.id
    index = index or #t.turns
    local turn = t.turns[index]
    self.visibleTurn = turn and turn.id
    local buttons = {}
    local title = t.selection.chapter ~= "" and t.selection.chapter or t.selection.title
    local lines = {self.strings.quote:format(short(t.selection.quote, 210))}
    if turn and turn.mode ~= "explain" then lines[#lines + 1] = turn.question end
    if not turn then
        lines[#lines + 1] = message or (Network:isConnected() and self.strings.fetching or self.strings.offline)
        if message then
            buttons[#buttons + 1] = {{text = self.strings.reload, callback = function() self:openThread(t) end}}
        end
    elseif turn.status == "done" then
        lines[#lines + 1] = turn.answer or ""
        for _, source in ipairs(turn.sources or {}) do
            lines[#lines + 1] = (source.title or self.strings.source) .. "\n" .. (source.url or "")
        end
        local model = turn.model
        if model == "codex" then model = self.strings.codex end
        if not model or model == "" then model = self.strings.unknown end
        buttons[#buttons + 1] = {{text = self.strings.model .. model, font_size = 15,
            font_bold = false, enabled = false, focusable = false}}
        local actions = {}
        local questions = turn.followups or {}
        if #questions > 0 then
            actions[#actions + 1] = {text = self.strings.followups:format(#questions), callback = function()
                local items = {}
                for _, question in ipairs(questions) do
                    items[#items + 1] = {text = question, callback = function()
                        if self.active == t.id then self:send(self.threads[t.id], question, "ask", turn.id) end
                    end}
                end
                self:pick(self.strings.follow_title, items, {items_per_page = 5, items_font_size = 21,
                    multilines_forced = true, onSwipe = scrollQuestions})
            end}
        end
        actions[#actions + 1] = {
            text = self.strings.rephrase, callback = function()
                local messages = I18n[t.selection.answer_language] or self.strings
                self:send(self.threads[t.id], messages.rephrase_prompt, "rephrase", turn.id)
            end,
        }
        actions[#actions + 1] = {
            text = self.strings.ask, callback = function()
                self:input(self.strings.ask_title, "", self.strings.send, function(q) self:send(self.threads[t.id], q, "ask", turn.id) end)
            end,
        }
        buttons[#buttons + 1] = actions
    elseif turn.status == "error" or turn.status == "rejected" then
        lines[#lines + 1] = turn.error or self.strings.no_answer
        if turn.status == "error" then
            buttons[#buttons + 1] = {{text = self.strings.retry, callback = function()
                UI:show(ConfirmBox:new{text = self.strings.retry_warning, ok_text = self.strings.retry,
                    ok_callback = function()
                        self:api("POST", "/api/turns/" .. turn.id .. "/retry", {}, function(code, reply)
                            if reply.id == turn.id and code >= 200 and code < 300 then
                                Cache.put(self.threads[t.id], reply)
                                self:save()
                                self:render(self.threads[t.id])
                                self:watchTurn(self.threads[t.id], reply)
                            else note(reply.error or self.strings.retry_error) end
                        end)
                    end})
            end}}
        end
    else
        local status_text = turn.status == "running" and self.strings.writing
            or self.strings.submitted
        if turn.status == "pending" and (turn.retry_count or 0) > 0 then
            status_text = self.strings.retrying
        elseif turn.status == "local" then
            status_text = Network:isConnected() and self.strings.sending or self.strings.queued
        end
        lines[#lines + 1] = message or status_text
        if turn.status == "local" and not self.inflight[turn.id] and (message or not Network:isConnected()) then
            buttons[#buttons + 1] = {{text = self.strings.outbox, callback = function() self:sendWaiting() end}}
        elseif turn.status ~= "local" and not Network:isConnected() then
            buttons[#buttons + 1] = {{text = self.strings.connect, callback = function()
                Network:runWhenConnected(function()
                    if not self.closed and self.active == t.id then self:refresh(t.id) end
                end)
            end}}
        end
    end
    local actions = {}
    if #t.turns > 1 then
        actions[#actions + 1] = {text = self.strings.conversations, callback = function()
            local items = {}
            for n = #t.turns, 1, -1 do
                local item = t.turns[n]
                local label = item.mode == "explain" and self.strings.first .. t.selection.quote or item.question
                local status = Cache.turnLabel(item, self.strings)
                items[#items + 1] = {text = status .. " · " .. short(label, 108), callback = function() self:render(t, n) end}
            end
            self:pick(self.strings.conversations, items)
        end}
    end
    actions[#actions + 1] = {text = self.strings.back, callback = function() self:closePanel() end}
    buttons[#buttons + 1] = actions
    self.viewer = TextViewer:new{
        title = title, text = table.concat(lines, "\n\n"), buttons_table = buttons,
        close_callback = function()
            self.viewer = nil
            self:closePanel()
        end,
    }
    UI:show(self.viewer)
    self:watchTurn(t, turn)
end

function Reader:onCloseDocument()
    self.closed = true
    if self.bookMenu then self.bookMenu.close_callback() end
    for _, timer in pairs(self.polls or {}) do UI:unschedule(timer) end
    self:closePanel()
end

return Reader
