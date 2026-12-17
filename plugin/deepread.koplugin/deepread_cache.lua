local Cache = {}

function Cache.position(selected)
    if type(selected.pos0) == "string" and type(selected.pos1) == "string" then
        return selected.pos0 .. "\n" .. selected.pos1
    end
    local a, b = selected.pos0, selected.pos1
    if type(a) ~= "table" or type(b) ~= "table" then return end
    local page = a.page or selected.page
    if type(page) ~= "number" or type(b.page or page) ~= "number" then return end
    if type(a.x) ~= "number" or type(a.y) ~= "number"
        or type(b.x) ~= "number" or type(b.y) ~= "number" then return end
    return string.format("page:%d:%.3f:%.3f/%d:%.3f:%.3f",
        page, a.x, a.y, b.page or page, b.x, b.y), page
end

function Cache.find(threads, book_id, anchor)
    for _, thread in pairs(threads) do
        if thread.selection.book_id == book_id and thread.selection.anchor == anchor then return thread end
    end
end

function Cache.put(thread, turn)
    thread.turn_counts = nil
    for index, existing in ipairs(thread.turns) do
        if existing.id == turn.id then thread.turns[index] = turn; return end
    end
    table.insert(thread.turns, turn)
end

function Cache.merge(remote, local_thread, outbox)
    for _, turn in ipairs(local_thread and local_thread.turns or {}) do
        if outbox[turn.id] then
            local found = false
            for _, known in ipairs(remote.turns) do
                if known.id == turn.id then found = true; break end
            end
            if not found then Cache.put(remote, turn) end
        end
    end
    return remote
end

function Cache.answerIndex(thread)
    for index = #thread.turns, 1, -1 do
        local turn = thread.turns[index]
        if turn.status == "done" and (turn.answer or ""):find("%S") then return index end
    end
end

local function turnStatus(turn)
    if turn.status == "done" and not (turn.answer or ""):find("%S") then return "error" end
    return turn.status == "rejected" and "error" or turn.status
end

local status_order = {"done", "error", "running", "pending", "local"}

function Cache.turnLabel(turn, strings)
    return strings[turnStatus(turn)] or strings.missing
end

function Cache.bookRow(thread, strings)
    local counts = {}
    for status, count in pairs(thread.turn_counts or {}) do counts[status] = count end
    local latest = thread.last_question_at or thread.created_at or 0
    for _, turn in ipairs(thread.turns) do
        latest = math.max(latest, turn.created_at or 0)
        if not thread.turn_counts or turn.status == "local" or turn.status == "rejected" then
            local status = turnStatus(turn)
            counts[status] = (counts[status] or 0) + 1
        end
    end
    local labels = {}
    for _, status in ipairs(status_order) do
        local count = counts[status] or 0
        if count > 0 then labels[#labels + 1] = strings[status] .. " " .. count end
    end
    return #labels > 0 and table.concat(labels, " · ") or strings.missing,
        latest > 0 and latest or thread.updated_at or 0
end

function Cache.remove(threads, outbox, thread_id)
    threads[thread_id] = nil
    for id, payload in pairs(outbox) do
        if payload.thread_id == thread_id then outbox[id] = nil end
    end
end

return Cache
