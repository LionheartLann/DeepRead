local json = require("json")
local M = {}

function M.validBase(base)
    if type(base) ~= "string" or base:find("[%s@?#%c]") then return false end
    return base:match("^https?://[%w%.%-]+:?%d*$") ~= nil
end

function M.matchesHost(host, names)
    host = host:lower()
    local ip = host:match("^%d+%.%d+%.%d+%.%d+$")
    for _, name in ipairs(names and names[ip and "iPAddress" or "dNSName"] or {}) do
        name = name:lower()
        if name == host then return true end
        if not ip and name:sub(1, 2) == "*." and name:find(".", 3, true) then
            local suffix = host:match("^[^.]+(%..+)$")
            if suffix == name:sub(2) then return true end
        end
    end
    return false
end

local function failure(reason)
    local err = tostring(reason):lower()
    local message = "network"
    if err:find("certificate") or err:find("handshake") or err:find("ssl") then
        message = "https"
    elseif err:find("host") or err:find("resolve") or err:find("name or service") then
        message = "dns"
    elseif err:find("timeout") then
        message = "timeout"
    end
    return "0\n" .. json.encode({connection_error = message})
end

local function exchange(base, token, method, path, payload)
    local http = require("socket.http")
    local ltn12 = require("ltn12")
    local socketutil = require("socketutil")
    socketutil:set_timeout(5, 10)
    local chunks, bytes = {}, 0
    local request = {
        url = base .. path, method = method, redirect = false,
        headers = {accept = "application/json", connection = "close", ["x-deepread-followups"] = "8"},
        sink = function(chunk)
            if chunk then
                bytes = bytes + #chunk
                if bytes > 4 * 1024 * 1024 then return nil, "response too large" end
                chunks[#chunks + 1] = chunk
            end
            return 1
        end,
    }
    if token then request.headers.authorization = "Bearer " .. token end
    if payload then
        local body = json.encode(payload)
        request.headers["content-type"] = "application/json"
        request.headers["content-length"] = tostring(#body)
        request.source = ltn12.source.string(body)
    end
    if base:match("^https://") then
        local new = require("ssl.https").tcp({verify = "peer", cafile = "data/ca-bundle.crt"})
        request.create = function()
            local conn = new()
            local connect = conn.connect
            conn.connect = function(self, host, port)
                connect(self, host, port)
                local cert = self.sock:getpeercertificate()
                local names = cert and cert:extensions()["2.5.29.17"]
                if not M.matchesHost(host, names) then
                    self:close()
                    return nil, "TLS certificate hostname mismatch"
                end
                return 1
            end
            return conn
        end
    end
    local ok, status = http.request(request)
    if not ok then return failure(status) end
    return tostring(status) .. "\n" .. table.concat(chunks)
end

-- Only the child touches sockets. Read the pipe after the complete HTTP
-- response is assembled, so a slow network never holds the reader's UI loop.
function M.request(base, token, method, path, body, cb)
    local ffiutil = require("ffi/util")
    local ui = require("ui/uimanager")
    local pid, fd = ffiutil.runInSubProcess(function(_, output)
        local ok, result = pcall(exchange, base, token, method, path, body)
        ffiutil.writeToFD(output, ok and result or failure(result), true)
    end, true)
    if not pid then cb(0, {}); return end
    local ticks = 0
    local function collect()
        if not ffiutil.isSubProcessDone(pid) then ui:scheduleIn(0.5, collect) end
    end
    local function poll()
        ticks = ticks + 1
        local done = ffiutil.isSubProcessDone(pid)
        if not done and ticks >= 80 then ffiutil.terminateSubProcess(pid) end
        if not done and (ffiutil.getNonBlockingReadSize(fd) or 0) == 0 then
            ui:scheduleIn(0.2, poll)
            return
        end
        local raw = ffiutil.readAllFromFD(fd)
        if not done then ui:scheduleIn(0.2, collect) end
        local status, data = raw:match("^(%d+)\n(.*)$")
        local ok, decoded = pcall(json.decode, data or "", json.decode.simple)
        cb(tonumber(status) or 0, ok and type(decoded) == "table" and decoded or {})
    end
    ui:scheduleIn(0.1, poll)
end
return M
