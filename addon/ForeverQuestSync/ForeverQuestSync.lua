-- Forever Quest Sync
-- Cichy addon bez komend i bez okienek. Zapisuje do SavedVariables (FQTSyncDB) dane postaci,
-- dziennik questów, listę ukończonych questów i krótką historię zdarzeń questowych.
-- WoW zapisuje ten plik na dysk przy /reload, wylogowaniu, zmianie postaci i wyjściu z gry:
--   WTF/Account/<KONTO>/SavedVariables/ForeverQuestSync.lua
--
-- Wydajność: addon nie ma pętli działającej co klatkę i nie reaguje na QUEST_LOG_UPDATE.
-- Działa tylko przy wejściu do gry, przyjęciu, oddaniu i usunięciu questa, awansie i wylogowaniu.
-- Odczyt stanu jest odkładany o 2 s, więc seria zdarzeń daje jeden odczyt.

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
        FQTSyncDB.v = 3
    end,
    PLAYER_ENTERING_WORLD = function()
        if ready then return end
        -- Dane questów bywają niepełne zaraz po wejściu do świata
        C_Timer.After(3, function()
            ready = true
            Snapshot()
        end)
    end,
    QUEST_ACCEPTED = function(a, b)
        LogEvent("accepted", b or a) -- Classic: (questLogIndex, questID), nowsze: (questID)
        QueueSnapshot()
    end,
    QUEST_TURNED_IN = function(questID)
        LogEvent("turnedin", questID)
        QueueSnapshot()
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
