-- Offline test of addon/ForeverQuestSync with a mocked WoW API.
-- Usage: lua5.1 tools/test_addon.lua <out SavedVariables file>
local out = assert(arg[1], "output path")

-- ---------- mock WoW API ----------
local timers = {}
C_Timer = { After = function(_, fn) timers[#timers + 1] = fn end }
local function runTimers() local t = timers; timers = {}; for _, fn in ipairs(t) do fn() end end

local handler, registered = nil, {}
function CreateFrame()
    return {
        SetScript = function(_, _, fn) handler = fn end,
        RegisterEvent = function(_, e) registered[e] = true end,
    }
end
local function fire(event, ...) assert(registered[event], "not registered: " .. event); handler(nil, event, ...) end

local clock = 1762700000
function time() clock = clock + 5; return clock end
function UnitName() return "Aerin" end
function GetRealmName() return "Forever PvE" end
function UnitRace() return "Skyborne", "SkyborneAlliance", 95 end
function UnitClass() return "Mage", "MAGE", 8 end
function UnitFactionGroup() return "Alliance", "Alliance" end
local level = 1
function UnitLevel() return level end
function UnitXP() return 120 end
function UnitXPMax() return 400 end
function GetMoney() return 1234 end
function GetRealZoneText() return "Zephras Isle" end
local chat = {}
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) chat[#chat + 1] = m end }
SlashCmdList = {}
local reloaded = false
function ReloadUI() reloaded = true end

local completed = { [92460] = true, [7] = true }
local log = {} -- ordered list of {id,title,level,complete,freq}
function GetQuestLogRewardMoney(id) return id == 92462 and 75 or 0 end
function GetQuestLogRewardXP(id) return id == 92462 and 340 or 0 end
C_DateAndTime = { GetSecondsUntilDailyReset = function() return 3600 end, GetSecondsUntilWeeklyReset = function() return 86400 end }
local titles = { [92461] = "Harmony in Balance", [92462] = "Infestation Investigation", [92463] = "The Cirrusfly Queen" }
C_QuestLog = {
    GetAllCompletedQuestIDs = function() local r = {}; for id in pairs(completed) do r[#r + 1] = id end; return r end,
    IsQuestFlaggedCompleted = function(id) return completed[id] or false end,
    GetNumQuestLogEntries = function() return #log + 1, #log end,
    GetInfo = function(i)
        if i == 1 then return { isHeader = true, title = "Zephras Isle" } end
        local q = log[i - 1]; if not q then return nil end
        return { isHeader = false, questID = q.id, title = q.title, level = q.level, frequency = q.freq or 0 }
    end,
    IsComplete = function(id) for _, q in ipairs(log) do if q.id == id then return q.complete end end return false end,
    IsFailed = function() return false end,
    GetTitleForQuestID = function(id) return titles[id] end,
}
-- reputacja (stare API: GetFactionInfoByID / GetNumFactions / GetFactionInfo)
local FAC = { [2778] = {"Windshapers", 5, 3000, 9000, 4500}, [2779] = {"High Order", 4, 0, 3000, 100},
              [470] = {"Ratchet", 4, 0, 3000, 1500}, [67] = {"Horde", 5, 3000, 9000, 3000} }
function GetFactionInfoByID(id) local t = FAC[id]; if t then return t[1], "", t[2], t[3], t[4], t[5] end end
local LAYOUT = { {"Horde", 67, true}, {"Ratchet", 470, false}, {"Other", nil, true} }
function GetNumFactions() return #LAYOUT end
function GetFactionInfo(i) local r = LAYOUT[i]; return r[1], "", 4, 0, 3000, 0, false, false, r[3], false, true, false, false, r[2] end
FACTION_STANDING_INCREASED = "Your reputation with %s has increased by %d."
FACTION_STANDING_DECREASED = "Your reputation with %s has decreased by %d."
local gt = 0
function GetTime() return gt end
-- sloty: GetItemInfoInstant(itemID) -> itemID, itemType, itemSubType, itemEquipLoc, icon, classID, subClassID
local instantCalls = 0
function GetItemInfoInstant(id) instantCalls = instantCalls + 1; return id, "Armor", "Leather", (id % 2 == 0) and "INVTYPE_HEAD" or "INVTYPE_FEET", 1, 4, 2 end
local function accept(id) log[#log + 1] = { id = id, title = titles[id], level = 1, complete = false }; fire("QUEST_ACCEPTED", #log, id) end
local function remove(id) for i, q in ipairs(log) do if q.id == id then table.remove(log, i) break end end; fire("QUEST_REMOVED", id) end

-- ---------- load addon ----------
assert(loadfile("addon/ForeverQuestSync/ForeverQuestSync_Data.lua"))()
local chunk = assert(loadfile("addon/ForeverQuestSync/ForeverQuestSync.lua"))
chunk("ForeverQuestSync", {})
fire("ADDON_LOADED", "ForeverQuestSync")
fire("PLAYER_ENTERING_WORLD", true, false)
runTimers()

accept(92461); accept(92462); accept(92463); runTimers()
log[1].complete = true                                                -- objectives of 92461 done (no event needed)
local c0 = FQTSyncDB.chars["Aerin-Forever PvE"]
assert(#c0.questLog == 3, "snapshot after accept")
fire("QUEST_TURNED_IN", 92461, 100, 0); completed[92461] = true; remove(92461); runTimers()
remove(92463); runTimers()                                            -- abandoned
level = 2; fire("PLAYER_LEVEL_UP", 2)
log[1] = log[1] -- 92462 still in log; mark it ready before logout
log[1].complete = true
log[1].freq = 1 -- pretend it is a daily quest
fire("PLAYER_LOGOUT")
assert(next(SlashCmdList) == nil, "no slash commands")
assert(#chat == 0, "addon must stay silent")
assert(not registered.QUEST_LOG_UPDATE, "QUEST_LOG_UPDATE must not be used")

-- ---------- assertions ----------
local c = FQTSyncDB.chars["Aerin-Forever PvE"]
assert(c and c.raceID == 95 and c.classFile == "MAGE" and c.level == 2, "char data")
assert(#c.questLog == 1 and c.questLog[1].id == 92462 and c.questLog[1].complete == true, "quest log")
assert(c.questLog[1].freq == 1, "daily frequency recorded")
assert(FQTSyncDB.freq[92462] == 1, "frequency remembered across snapshots")
assert(FQTSyncDB.rewards[92462] and FQTSyncDB.rewards[92462].m == 75 and FQTSyncDB.rewards[92462].x == 340, "rewards recorded")
assert(FQTSyncDB.rewards[92461] and FQTSyncDB.rewards[92461].x == 100 and FQTSyncDB.rewards[92461].m == nil, "exact XP from turn-in, no zero money")
assert(FQTSyncDB.turnins[92461] and FQTSyncDB.turnins[92461].r == nil, "turn-in without reputation")
-- sloty: jeden odczyt na wersję listy
assert(FQTSyncDB.slotsVersion == FQS_DATA.version and instantCalls == #FQS_DATA.items, "slots read once")
local nSlots = 0; for _ in pairs(FQTSyncDB.slots) do nSlots = nSlots + 1 end
assert(nSlots == #FQS_DATA.items, "every item slot stored")
-- stan reputacji i układ grup
assert(c.rep[470] and c.rep[470].n == "Ratchet" and c.rep[470].s == 4 and c.rep[470].v == 1500, "faction standing")
assert(c.rep[2778].s == 5 and c.repLayout[1].h == true and c.repLayout[1].id == 67 and c.repLayout[2].id == 470, "reputation layout")
assert(FQTSyncDB.dailyReset == c.updated + 3600 and FQTSyncDB.weeklyReset == c.updated + 86400, "reset times")
local done = {}; for _, id in ipairs(c.completed) do done[id] = true end
assert(done[92461] and done[92460] and done[7], "completed")
local kinds = {}
for _, e in ipairs(c.events) do kinds[#kinds + 1] = e.e .. ":" .. tostring(e.id) end
local got = table.concat(kinds, ",")
local want = "accepted:92461,accepted:92462,accepted:92463,turnedin:92461,removed:92461,removed:92463,levelup:2"
assert(got == want, "events: " .. got)
print("addon OK: " .. got)

-- ---------- reputacja z komunikatów gry przy oddaniu questa ----------
gt = 100.0; fire("CHAT_MSG_COMBAT_FACTION_CHANGE", "Your reputation with Windshapers has increased by 50.")   -- tuż przed
gt = 100.1; fire("QUEST_TURNED_IN", 92464, 340, 75)
gt = 100.2; fire("CHAT_MSG_COMBAT_FACTION_CHANGE", "Your reputation with High Order has increased by 25.")    -- tuż po
gt = 100.3; fire("CHAT_MSG_COMBAT_FACTION_CHANGE", "Your reputation with Bloodsail Buccaneers has decreased by 10.") -- frakcja spoza listy
gt = 106.0; fire("CHAT_MSG_COMBAT_FACTION_CHANGE", "Your reputation with Ratchet has increased by 5.")        -- mob, później
runTimers()
local ti = FQTSyncDB.turnins[92464]
assert(ti and ti.x == 340 and ti.m == 75 and ti.l == 2, "turn-in XP/money")
assert(ti.r[2778] == 50 and ti.r[2779] == 25, "reputation attributed (before/after turn-in)")
assert(ti.r["Bloodsail Buccaneers"] == -10, "unknown faction kept by name, decrease negative")
assert(ti.r[470] == nil, "later reputation (mob kill) not attributed")
assert(FQTSyncDB.rewards[92464].x == 340 and FQTSyncDB.rewards[92464].m == 75, "exact rewards stored")
-- drugi login: sloty nie są czytane ponownie
instantCalls = 0
fire("PLAYER_LOGOUT")
print("reputation OK: 2778=" .. ti.r[2778] .. " 2779=" .. ti.r[2779] .. " Bloodsail=" .. ti.r["Bloodsail Buccaneers"])

-- ---------- write SavedVariables the way WoW formats them ----------
local function q(s) return '"' .. s:gsub('\\', '\\\\'):gsub('"', '\\"'):gsub("\n", "\\n") .. '"' end
local function ser(v, ind)
    if type(v) == "string" then return q(v) end
    if type(v) ~= "table" then return tostring(v) end
    local lines, n = { "{" }, #v
    for i = 1, n do lines[#lines + 1] = ind .. "\t" .. ser(v[i], ind .. "\t") .. ", -- [" .. i .. "]" end
    local keys = {}
    for k in pairs(v) do if not (type(k) == "number" and k >= 1 and k <= n) then keys[#keys + 1] = k end end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    for _, k in ipairs(keys) do
        local key = type(k) == "string" and q(k) or tostring(k)
        lines[#lines + 1] = ind .. "\t[" .. key .. "] = " .. ser(v[k], ind .. "\t") .. ","
    end
    lines[#lines + 1] = ind .. "}"
    return table.concat(lines, "\n")
end
local f = assert(io.open(out, "w"))
f:write("\nFQTSyncDB = " .. ser(FQTSyncDB, "") .. "\n")
f:close()
print("wrote " .. out)
