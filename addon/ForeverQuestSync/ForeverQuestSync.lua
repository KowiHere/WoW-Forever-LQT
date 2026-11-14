-- Forever Quest Sync
-- Cichy addon bez komend i bez okienek. Zapisuje do SavedVariables (FQTSyncDB) dane postaci,
-- dziennik questów, listę ukończonych questów i krótką historię zdarzeń questowych.
-- WoW zapisuje ten plik na dysk przy /reload, wylogowaniu, zmianie postaci i wyjściu z gry:
--   WTF/Account/<KONTO>/SavedVariables/ForeverQuestSync.lua
--
-- Wydajność: addon nie ma pętli działającej co klatkę i nie reaguje na QUEST_LOG_UPDATE.
-- Działa tylko przy wejściu do gry, przyjęciu, oddaniu i usunięciu questa, awansie, zmianie
-- reputacji (komunikat gry o reputacji) i wylogowaniu.
-- Odczyt stanu jest odkładany o 2 s, więc seria zdarzeń daje jeden odczyt.
-- Sloty przedmiotów z nagród są odczytywane raz (po aktualizacji listy w ForeverQuestSync_Data.lua).

local ADDON_NAME = ...
local MAX_EVENTS = 300
local SNAPSHOT_DELAY = 2

local ready = false
local pending = false

local function Char()
    local key = (UnitName("player") or "?") .. "-" .. (GetRealmName() or "?")
    local c = FQTSyncDB.chars[key]
    if not c then
        c = { events = {} }
        FQTSyncDB.chars[key] = c
    end
    FQTSyncDB.lastChar = key
    return c
end

-- API z zapasowymi ścieżkami: nowe C_QuestLog albo stare funkcje globalne
local function CompletedQuestIDs()
    local ids = {}
    if C_QuestLog and C_QuestLog.GetAllCompletedQuestIDs then
        local list = C_QuestLog.GetAllCompletedQuestIDs()
        if list then
            for i = 1, #list do ids[i] = list[i] end
        end
    elseif GetQuestsCompleted then
        for id, done in pairs(GetQuestsCompleted() or {}) do
            if done then ids[#ids + 1] = id end
        end
    end
    table.sort(ids)
    return ids
end

local function ScanQuestLog()
    local out = {}
    local freqs = FQTSyncDB.freq -- trwała mapa: questID -> 1 (dzienny) / 2 (tygodniowy)
    local useC = C_QuestLog and C_QuestLog.GetInfo
    local n = useC and C_QuestLog.GetNumQuestLogEntries and C_QuestLog.GetNumQuestLogEntries()
        or (GetNumQuestLogEntries and GetNumQuestLogEntries()) or 0
    for i = 1, n do
        if useC then
            local info = C_QuestLog.GetInfo(i)
            local id = info and not info.isHeader and info.questID
            if id and id > 0 then
                out[#out + 1] = {
                    id = id, title = info.title, level = info.level,
                    complete = (C_QuestLog.IsComplete and C_QuestLog.IsComplete(id)) and true or false,
                    failed = (C_QuestLog.IsFailed and C_QuestLog.IsFailed(id)) and true or false,
                    freq = (info.frequency and info.frequency > 0) and info.frequency or nil, -- 1 dzienny, 2 tygodniowy
                }
            end
        else
            local title, level, _, isHeader, _, isComplete, frequency, id = GetQuestLogTitle(i)
            if title and not isHeader and id and id > 0 then
                out[#out + 1] = { id = id, title = title, level = level,
                                  complete = isComplete == 1, failed = isComplete == -1,
                                  freq = (frequency and frequency > 0) and frequency or nil }
            end
        end
    end
    -- Nagrody z gry (pieniądze i XP) – tylko nowe API, które przyjmuje ID questa.
    -- Trwała mapa: questID -> {m = miedziaki, x = XP, l = poziom postaci przy odczycie}
    local rewards = FQTSyncDB.rewards
    local level = UnitLevel("player")
    for _, q in ipairs(out) do
        if q.freq then freqs[q.id] = q.freq end
        if useC then
            local okM, money = pcall(GetQuestLogRewardMoney, q.id)
            local okX, xp = pcall(GetQuestLogRewardXP, q.id)
            money = okM and type(money) == "number" and money > 0 and money or nil
            xp = okX and type(xp) == "number" and xp > 0 and xp or nil
            if money or xp then rewards[q.id] = { m = money, x = xp, l = level } end
        end
    end
    return out
end

---------------------------------------------------------------------------------------------
-- Reputacja: stan frakcji czytany po ID (bez rozwijania okna reputacji) i układ grup z gry
---------------------------------------------------------------------------------------------
local factionIDs = {} -- nazwa frakcji -> ID (do komunikatów o reputacji)

local function FactionByID(id)
    if C_Reputation and C_Reputation.GetFactionDataByID then
        local ok, f = pcall(C_Reputation.GetFactionDataByID, id)
        if ok and type(f) == "table" and f.name and f.name ~= "" then
            return f.name, f.reaction, f.currentReactionThreshold, f.nextReactionThreshold, f.currentStanding
        end
    end
    if GetFactionInfoByID then
        local ok, name, _, standing, barMin, barMax, barValue = pcall(GetFactionInfoByID, id)
        if ok and name and name ~= "" then return name, standing, barMin, barMax, barValue end
    end
end

-- Widoczne wiersze okna reputacji (nagłówki grup i frakcje) w kolejności z gry
local function ReputationLayout()
    local rows = {}
    if C_Reputation and C_Reputation.GetNumFactions and C_Reputation.GetFactionDataByIndex then
        for i = 1, C_Reputation.GetNumFactions() or 0 do
            local ok, f = pcall(C_Reputation.GetFactionDataByIndex, i)
            if ok and type(f) == "table" and f.name then
                rows[#rows + 1] = { id = f.factionID, n = f.name,
                                    h = (f.isHeader and not f.isChild) and true or nil,
                                    sub = (f.isHeader and f.isChild) and true or nil }
            end
        end
    elseif GetNumFactions and GetFactionInfo then
        for i = 1, GetNumFactions() or 0 do
            local name, _, _, _, _, _, _, _, isHeader, _, _, _, isChild, factionID = GetFactionInfo(i)
            if name then
                rows[#rows + 1] = { id = factionID, n = name,
                                    h = (isHeader and not isChild) and true or nil,
                                    sub = (isHeader and isChild) and true or nil }
            end
        end
    end
    return rows
end

local function ReadReputation(c)
    local layout = ReputationLayout()
    local ids, seen, rep = {}, {}, {}
    for _, id in ipairs(FQS_DATA and FQS_DATA.factions or {}) do ids[#ids + 1] = id end
    for _, r in ipairs(layout) do if r.id and r.id > 0 then ids[#ids + 1] = r.id end end
    for _, id in ipairs(ids) do
        if not seen[id] then
            seen[id] = true
            local name, standing, lo, hi, val = FactionByID(id)
            if name and standing then
                rep[id] = { n = name, s = standing, lo = lo, hi = hi, v = val }
                factionIDs[name] = id
            end
        end
    end
    c.rep, c.repLayout = rep, layout
end

---------------------------------------------------------------------------------------------
-- Sloty przedmiotów z nagród: jeden odczyt z danych klienta (GetItemInfoInstant, bez serwera)
---------------------------------------------------------------------------------------------
local function ReadItemSlots()
    if not FQS_DATA or FQTSyncDB.slotsVersion == FQS_DATA.version then return end
    local getInstant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    if not getInstant then return end
    local slots = {}
    for _, id in ipairs(FQS_DATA.items) do
        local ok, _, _, _, equipLoc = pcall(getInstant, id)
        if ok and type(equipLoc) == "string" and equipLoc ~= "" then slots[id] = equipLoc end
    end
    FQTSyncDB.slots, FQTSyncDB.slotsVersion = slots, FQS_DATA.version
end

---------------------------------------------------------------------------------------------
-- Oddanie questa: dokładne XP i pieniądze oraz reputacja z komunikatów gry
-- („Your reputation with X has increased by N.”) z krótkiego okna wokół oddania.
---------------------------------------------------------------------------------------------
local repPatterns
local function BuildRepPatterns()
    repPatterns = {}
    local function add(fmt, sign)
        if type(fmt) ~= "string" then return end
        fmt = fmt:gsub("%%%d%$", "%%") -- „%1$s” -> „%s” (numerowane parametry w niektórych językach)
        local p = fmt:gsub("([%(%)%.%%%+%-%*%?%[%]%^%$])", "%%%1")
        p = p:gsub("%%%%%d?%$?s", "(.+)"):gsub("%%%%%d?%$?d", "(%%d+)")
        repPatterns[#repPatterns + 1] = { p = "^" .. p, sign = sign }
    end
    add(FACTION_STANDING_INCREASED, 1)
    add(FACTION_STANDING_DECREASED, -1)
end

local REP_BEFORE, REP_AFTER = 0.3, 1.0 -- sekundy: komunikat przed oddaniem / po oddaniu
local repLog = {}   -- nieprzypisane komunikaty: {t, n, d}
local turnins = {}  -- oddania czekające na komunikaty: {id, t, r}

local function Attribute(msgT, name, delta)
    for i = #turnins, 1, -1 do
        local ti = turnins[i]
        if msgT >= ti.t - REP_BEFORE and msgT <= ti.t + REP_AFTER then
            local key = factionIDs[name] or name
            ti.r[key] = (ti.r[key] or 0) + delta
            return true
        end
    end
    return false
end

local function Snapshot()
    if not ready then return end
    local c = Char()
    local _, raceFile, raceID = UnitRace("player")
    local _, classFile, classID = UnitClass("player")
    c.name, c.realm = UnitName("player"), GetRealmName()
    c.raceFile, c.raceID, c.classFile, c.classID = raceFile, raceID, classFile, classID
    c.faction = UnitFactionGroup("player")
    c.level = UnitLevel("player")
    c.xp, c.xpMax = UnitXP("player"), UnitXPMax("player")
    c.zone = GetRealZoneText and GetRealZoneText() or nil
    c.questLog = ScanQuestLog()
    pcall(ReadReputation, c)
    -- Lista ukończonych nigdy nie maleje; krótsza oznacza, że gra jeszcze nie podała danych
    local completed = CompletedQuestIDs()
    if #completed >= #(c.completed or {}) then c.completed = completed end
    c.updated = time()
    -- Godziny resetu questów dziennych i tygodniowych (czas uniksowy)
    if C_DateAndTime then
        if C_DateAndTime.GetSecondsUntilDailyReset then
            FQTSyncDB.dailyReset = c.updated + C_DateAndTime.GetSecondsUntilDailyReset()
        end
        if C_DateAndTime.GetSecondsUntilWeeklyReset then
            FQTSyncDB.weeklyReset = c.updated + C_DateAndTime.GetSecondsUntilWeeklyReset()
        end
    end
end

local function QueueSnapshot()
    if pending or not ready then return end
    pending = true
    C_Timer.After(SNAPSHOT_DELAY, function()
        pending = false
        Snapshot()
    end)
end

local function LogEvent(kind, questID)
    if not ready then return end
    local events = Char().events
    events[#events + 1] = { t = time(), e = kind, id = questID }
    while #events > MAX_EVENTS do table.remove(events, 1) end
end

local handlers = {
    ADDON_LOADED = function(name)
        if name ~= ADDON_NAME then return end
        FQTSyncDB = FQTSyncDB or {}
        FQTSyncDB.chars = FQTSyncDB.chars or {}
        FQTSyncDB.freq = FQTSyncDB.freq or {}
        FQTSyncDB.rewards = FQTSyncDB.rewards or {}
        FQTSyncDB.turnins = FQTSyncDB.turnins or {}
        FQTSyncDB.v = 4
    end,
    PLAYER_ENTERING_WORLD = function()
        if ready then return end
        -- Dane questów bywają niepełne zaraz po wejściu do świata
        C_Timer.After(3, function()
            ready = true
            BuildRepPatterns()
            pcall(ReadItemSlots)
            Snapshot()
        end)
    end,
    QUEST_ACCEPTED = function(a, b)
        LogEvent("accepted", b or a) -- Classic: (questLogIndex, questID), nowsze: (questID)
        QueueSnapshot()
    end,
    QUEST_TURNED_IN = function(questID, xpReward, moneyReward)
        LogEvent("turnedin", questID)
        if questID and ready then
            local now = GetTime()
            local ti = { id = questID, t = now, r = {} }
            turnins[#turnins + 1] = ti
            -- komunikat mógł przyjść tuż przed zdarzeniem oddania
            for i = #repLog, 1, -1 do
                local e = repLog[i]
                if e.t >= now - REP_BEFORE then
                    local key = factionIDs[e.n] or e.n
                    ti.r[key] = (ti.r[key] or 0) + e.d
                    table.remove(repLog, i)
                end
            end
            local level = UnitLevel("player")
            C_Timer.After(REP_AFTER + 0.2, function()
                for i = #turnins, 1, -1 do if turnins[i] == ti then table.remove(turnins, i) end end
                FQTSyncDB.turnins[questID] = { x = xpReward, m = moneyReward, l = level, t = time(),
                                               r = next(ti.r) and ti.r or nil }
                if (xpReward and xpReward > 0) or (moneyReward and moneyReward > 0) then
                    FQTSyncDB.rewards[questID] = { x = (xpReward and xpReward > 0) and xpReward or nil,
                                                   m = (moneyReward and moneyReward > 0) and moneyReward or nil,
                                                   l = level }
                end
            end)
        end
        QueueSnapshot()
    end,
    CHAT_MSG_COMBAT_FACTION_CHANGE = function(msg)
        if not ready or type(msg) ~= "string" then return end
        for _, pat in ipairs(repPatterns or {}) do
            local name, amount = msg:match(pat.p)
            if name and tonumber(amount) then
                local now, delta = GetTime(), tonumber(amount) * pat.sign
                if not Attribute(now, name, delta) then
                    repLog[#repLog + 1] = { t = now, n = name, d = delta }
                    while #repLog > 0 and repLog[1].t < now - REP_BEFORE do table.remove(repLog, 1) end
                end
                QueueSnapshot()
                return
            end
        end
    end,
    QUEST_REMOVED = function(questID)
        -- Oddany albo porzucony; tracker rozróżnia to po liście ukończonych
        LogEvent("removed", questID)
        QueueSnapshot()
    end,
    PLAYER_LEVEL_UP = function(level)
        LogEvent("levelup", level)
        QueueSnapshot()
    end,
    PLAYER_LOGOUT = function()
        pcall(Snapshot) -- ostatni odczyt tuż przed zapisem pliku przez grę
    end,
}

local frame = CreateFrame("Frame")
frame:SetScript("OnEvent", function(_, event, ...) handlers[event](...) end)
for event in pairs(handlers) do frame:RegisterEvent(event) end
