#!/usr/bin/env python3
"""Build a compact WoW: Forever quest database (JSON) from a QuestieDB checkout.

The Lua sources are parsed as *data* (a small Lua table-literal parser below); no Lua
code from the checkout is executed.

Merge order mirrors QuestieDB's tools/export-forever.lua:
  1. data/Forever/forever*DB.lua                         (converted Era baseline)
  2. src/corrections/Forever/legacy/*Fixes.lua  :Load() (inherited Era corrections)
  3. src/corrections/Forever/generated/foreverBase*.lua (Forever delta-base, new content)
  4. src/corrections/Forever/traces/forever*Traces.lua  (trace corrections)
  5. src/corrections/Forever/forever*Fixes.lua  :Load() (authored Forever corrections)

Usage: python3 -I build_db.py <questiedb-checkout> <out.json> [questie-checkout] [questiedb-rev]
"""
import json
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------------------
# Lua literal tokenizer / parser
# --------------------------------------------------------------------------------------
TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<lcomment>--\[(?P<lceq>=*)\[.*?\](?P=lceq)\])
  | (?P<comment>--[^\n]*)
  | (?P<lstr>\[(?P<lseq>=*)\[.*?\](?P=lseq)\])
  | (?P<num>0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
  | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<op>\.\.|==|~=|<=|>=|[{}\[\]()=,;.:+\-*/#<>])
""", re.S | re.X)

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "\n": "\n", "a": "\a", "b": "\b"}


def unescape(body):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n.isdigit():
                m = re.match(r"\d{1,3}", body[i + 1:])
                out.append(chr(int(m.group())))
                i += 1 + len(m.group())
                continue
            out.append(ESCAPES.get(n, n))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def tokenize(src):
    toks, pos = [], 0
    n = len(src)
    while pos < n:
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise SyntaxError(f"bad char {src[pos]!r} at {pos}: {src[pos:pos+60]!r}")
        pos = m.end()
        k = m.lastgroup
        if k in ("ws", "comment", "lcomment"):
            continue
        if k in ("lceq", "lseq"):
            k = "lcomment" if m.group("lcomment") else "lstr"
            if k == "lcomment":
                continue
        v = m.group(k)
        if k == "num":
            v = int(v, 16) if v.lower().startswith("0x") else (float(v) if any(c in v for c in ".eE") else int(v))
            if isinstance(v, float) and v.is_integer() and "." not in m.group(k):
                v = int(v)
        elif k == "str":
            v = unescape(v[1:-1])
            k = "str"
        elif k == "lstr":
            body = re.match(r"\[(=*)\[(.*)\]\1\]", v, re.S).group(2)
            if body.startswith("\n"):
                body = body[1:]
            v, k = body, "str"
        toks.append((k, v))
    toks.append(("eof", None))
    return toks


class Unresolved:
    """A value we could not evaluate (runtime-only symbol); field is skipped."""
    def __repr__(self):
        return "<?>"


UNRESOLVED = Unresolved()


class Parser:
    def __init__(self, toks, symbols):
        self.t, self.i, self.sym = toks, 0, symbols

    def peek(self, o=0):
        return self.t[self.i + o]

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def expect(self, v):
        k, val = self.next()
        if val != v:
            raise SyntaxError(f"expected {v!r}, got {val!r} near token {self.i}: {self.t[self.i-5:self.i+5]}")

    # expression with + - * (left assoc), enough for constant arithmetic in corrections
    def expr(self):
        left = self.term()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-", ".."):
            op = self.next()[1]
            right = self.term()
            left = self.binop(op, left, right)
        return left

    def term(self):
        left = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/"):
            op = self.next()[1]
            right = self.unary()
            left = self.binop(op, left, right)
        return left

    @staticmethod
    def binop(op, a, b):
        if a is UNRESOLVED or b is UNRESOLVED:
            return UNRESOLVED
        try:
            if op == "+": return a + b
            if op == "-": return a - b
            if op == "*": return a * b
            if op == "/": return a / b
            if op == "..": return str(a) + str(b)
        except TypeError:
            return UNRESOLVED

    def unary(self):
        k, v = self.peek()
        if k == "op" and v == "-":
            self.next()
            x = self.unary()
            return UNRESOLVED if x is UNRESOLVED else -x
        return self.primary()

    def primary(self):
        k, v = self.next()
        if k in ("num", "str"):
            return v
        if k == "op" and v == "{":
            return self.table()
        if k == "op" and v == "(":
            x = self.expr()
            self.expect(")")
            return x
        if k == "name":
            if v == "nil": return None
            if v == "true": return True
            if v == "false": return False
            path = [v]
            while True:
                pk, pv = self.peek()
                if pk == "op" and pv in (".", ":") and self.peek(1)[0] == "name":
                    self.next(); path.append(self.next()[1])
                elif pk == "op" and pv == "[" and path:
                    # index expression like raceMaskById[4]
                    self.next(); idx = self.expr(); self.expect("]"); path.append(idx)
                else:
                    break
            if self.peek() == ("op", "("):  # function call
                self.next()
                args = []
                while self.peek() != ("op", ")"):
                    args.append(self.expr())
                    if self.peek() == ("op", ","):
                        self.next()
                self.next()
                if path == ["l10n"] and args:
                    return args[0]
                return UNRESOLVED
            return self.resolve(path)
        raise SyntaxError(f"unexpected token {k} {v!r} at {self.i}")

    def resolve(self, path):
        cur = self.sym
        for p in path:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                return UNRESOLVED
        return cur

    def table(self):
        out, n = {}, 0
        while True:
            k, v = self.peek()
            if k == "op" and v == "}":
                self.next()
                return out
            if k == "op" and v == "[":
                self.next(); key = self.expr(); self.expect("]"); self.expect("=")
                val = self.expr()
                if key is not UNRESOLVED and val is not None:
                    out[key] = val
            elif k == "name" and self.peek(1) == ("op", "="):
                self.next(); self.next()
                val = self.expr()
                if val is not None:
                    out[v] = val
            else:
                n += 1
                val = self.expr()
                if val is not None:
                    out[n] = val
            if self.peek()[0] == "op" and self.peek()[1] in (",", ";"):
                self.next()


def lua_value(text, symbols=None):
    p = Parser(tokenize(text), symbols or {})
    return p.expr()


def to_plain(v):
    """Lua table dict -> list when it is a 1..n sequence (holes become None), recursively."""
    if isinstance(v, dict):
        if v and all(isinstance(k, int) and k >= 1 for k in v):
            m = max(v)
            if m <= 4 * len(v) + 4:
                return [to_plain(v.get(i)) for i in range(1, m + 1)]
        return {str(k): to_plain(x) for k, x in v.items()}
    if isinstance(v, float) and v.is_integer() and abs(v) < 2**53:
        return v
    return v


# --------------------------------------------------------------------------------------
# Constants (symbol table) from src/corrections/enum
# --------------------------------------------------------------------------------------
def enum_block(text, name):
    m = re.search(r"constants\." + name + r"\s*=\s*\{", text)
    if not m:
        return {}
    depth, i = 1, m.end()
    while depth:
        c = text[i]
        if c == "{": depth += 1
        elif c == "}": depth -= 1
        i += 1
    body = text[m.end():i - 1]
    return {k: int(v) for k, v in re.findall(r"^\s*([A-Z_0-9]+)\s*=\s*(-?\d+)\s*,", body, re.M)}


def build_symbols(root):
    enum = root / "src/corrections/enum"
    zones = (enum / "zones.lua").read_text()
    quests = (enum / "quests.lua").read_text()
    factions = (enum / "factions.lua").read_text()
    profs = (enum / "professions.lua").read_text()
    race = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16, 6: 32, 7: 64, 8: 128, 9: 256, 95: 4294967296, 96: 8589934592}
    ca = race[1] + race[3] + race[4] + race[7]
    ch = race[2] + race[5] + race[6] + race[8]
    raceKeys = dict(NONE=0, HUMAN=1, ORC=2, DWARF=4, NIGHT_ELF=8, UNDEAD=16, TAUREN=32, GNOME=64,
                    TROLL=128, GOBLIN=256, SKYBORNE_ALLIANCE=race[95], SKYBORNE_HORDE=race[96],
                    ALL_ALLIANCE=ca + race[95], ALL_HORDE=ch + race[96])
    classKeys = dict(NONE=0, WARRIOR=1, PALADIN=2, HUNTER=4, ROGUE=8, PRIEST=16, DEATH_KNIGHT=32,
                     SHAMAN=64, MAGE=128, WARLOCK=256, MONK=512, DRUID=1024, ALL_CLASSES=1503)
    keymaps = {}
    for kind in ("quest", "npc", "object", "item"):
        text = (root / f"data/Forever/forever{kind.capitalize()}DB.lua").read_text()
        header = text.split(f"QuestieDB.{kind}Data")[0]
        km = {}
        for name, idx in re.findall(r"^    \['([A-Za-z]+)'\] = (\d+),", header, re.M):
            idx = int(idx)
            km[name], km[name + "_add"], km[name + "_remove"] = idx, idx + 1000, idx - 1000
        assert km.get("name") == 1, (kind, km)
        keymaps[kind + "Keys"] = km
    sym = {
        **keymaps,
        "raceIDs": raceKeys, "classIDs": classKeys,
        "zoneIDs": enum_block(zones, "zoneIDs"),
        "sortKeys": enum_block(quests, "sortKeys"),
        "specialFlags": enum_block(quests, "specialFlags"),
        "questFlags": enum_block(quests, "questFlags"),
        "factionIDs": enum_block(factions, "factionIDs"),
        "profKeys": enum_block(profs, "professionKeys"),
        "specKeys": enum_block(profs, "specializationKeys"),
    }
    return sym


# --------------------------------------------------------------------------------------
# Loading data + corrections
# --------------------------------------------------------------------------------------
def load_base(path):
    text = path.read_text()
    m = re.search(r"Data = \[(=*)\[(.*)\]\1\]", text, re.S)
    body = m.group(2).strip()
    assert body.startswith("return"), body[:40]
    return lua_value(body[len("return"):])


def function_return_table(text, func_name):
    """Return the source of the table literal returned by `function X:<func_name>()`."""
    m = re.search(r"function\s+[A-Za-z_]+:" + func_name + r"\(\)", text)
    if not m:
        return None
    r = re.compile(r"^\s{4}return\s*\{", re.M).search(text, m.end())
    start = r.end() - 1
    # find matching brace with the tokenizer (strings/comments safe)
    return text[start:]


def load_correction(path, symbols, func="Load"):
    text = path.read_text()
    src = function_return_table(text, func)
    if src is None:
        return {}
    p = Parser(tokenize(src), symbols)
    p.expect("{")
    return p.table()


def contains(lst, v):
    return any(x == v for x in lst)


def seq(d):
    if d is None: return []
    if isinstance(d, dict):
        return [d[k] for k in sorted(k for k in d if isinstance(k, int))]
    return list(d)


def apply_add(old, add, remove=False):
    """Approximate QuestieDB tablePatch: grouped tables patch per slot, lists append/remove."""
    old = dict(old) if isinstance(old, dict) else {}
    if not isinstance(add, dict):
        return old
    grouped = all(isinstance(v, dict) for v in add.values()) and any(isinstance(k, int) for k in add)
    if grouped and all(isinstance(v, dict) for v in old.values()) and \
            all(all(not isinstance(x, dict) or True for x in v.values()) for v in add.values()):
        # e.g. startedBy_add = {nil, {objId}} -> slot-wise list patch
        is_slotwise = all(all(not isinstance(x, dict) for x in v.values()) for v in add.values())
        if is_slotwise:
            for slot, ids in add.items():
                cur = seq(old.get(slot))
                for x in seq(ids):
                    if remove:
                        cur = [y for y in cur if y != x]
                    elif not contains(cur, x):
                        cur.append(x)
                old[slot] = {i + 1: v for i, v in enumerate(cur)}
            return old
    cur = seq(old)
    for x in seq(add):
        if remove:
            cur = [y for y in cur if y != x]
        elif not contains(cur, x):
            cur.append(x)
    return {i + 1: v for i, v in enumerate(cur)}


def merge(db, fixes):
    for eid, fields in fixes.items():
        if not isinstance(eid, int) or not isinstance(fields, dict):
            continue
        row = db.setdefault(eid, {})
        for key, val in fields.items():
            if not isinstance(key, int) or val is UNRESOLVED or contains_unresolved(val):
                continue
            if key > 1000:
                row[key - 1000] = apply_add(row.get(key - 1000), val)
            elif key < 0:
                row[key + 1000] = apply_add(row.get(key + 1000), val, remove=True)
            else:
                row[key] = val


def contains_unresolved(v):
    if v is UNRESOLVED: return True
    if isinstance(v, dict):
        return any(contains_unresolved(x) for x in v.values())
    return False


def scrub(v):
    """Drop unresolved leaves (e.g. Questie.ICON_TYPE_* in extraObjectives)."""
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items() if x is not UNRESOLVED}
    return v


def load_entity(root, sym, kind, legacy, generated, traces, authored):
    base = root / "src/corrections/Forever"
    db = load_base(root / f"data/Forever/forever{kind}DB.lua")
    steps = [(base / "legacy" / legacy, "Load") if legacy else None,
             (base / "generated" / generated, "Load") if generated else None,
             (base / "traces" / traces, "Load") if traces else None,
             (base / authored, "Load") if authored else None]
    report = {"base": len(db)}
    base_ids = set(db)
    for step in steps:
        if not step:
            continue
        path, fn = step
        if not path.exists():
            continue
        fixes = load_correction(path, sym, fn)
        before = len(db)
        merge(db, {k: scrub(v) for k, v in fixes.items()})
        report[path.name] = {"entries": len(fixes), "new": len(db) - before}
    return db, report, base_ids


# --------------------------------------------------------------------------------------
# Output shaping
# --------------------------------------------------------------------------------------
def pretty(sym_name):
    words = sym_name.replace("_", " ").title().split()
    small = {"Of", "The", "And", "In"}
    return " ".join(w if i == 0 or w not in small else w.lower() for i, w in enumerate(words))


def first_spawn(spawns):
    if not isinstance(spawns, dict):
        return None
    for zone, coords in spawns.items():
        cs = seq(coords)
        if cs and isinstance(cs[0], dict):
            c = seq(cs[0])
            if len(c) >= 2:
                return [zone, round(float(c[0]), 1), round(float(c[1]), 1)]
    return None


EXTRA_ZONES = {
    9: "Northshire Valley", 24: "Northshire Abbey", 25: "Blackrock Mountain", 77: "Anvilmar",
    132: "Coldridge Valley", 154: "Deathknell", 188: "Shadowglen", 220: "Red Cloud Mesa",
    221: "Camp Narache", 363: "Valley of Trials", 702: "Rut'theran Village", 978: "Zul'Farrak",
    1116: "Feathermoon Stronghold", 1517: "Uldaman", 1717: "Razorfen Kraul", 1769: "Timbermaw Hold",
    1857: "Thoradin's Wall",
}
NAME_FIXES = {"Zul Gurub": "Zul'Gurub", "Ahn Qiraj": "Ahn'Qiraj", "Ahn Qiraj War": "Ahn'Qiraj War Effort",
              "Un Goro Crater": "Un'Goro Crater", "Zul Farrak": "Zul'Farrak", "Onyxias Lair": "Onyxia's Lair",
              "Ruins of Ahn Qiraj": "Ruins of Ahn'Qiraj", "Temple of Ahn Qiraj": "Temple of Ahn'Qiraj"}


def load_blacklist(questie_root):
    """Quests Questie hides on Era-rules clients (Forever uses Era content rules)."""
    if not questie_root:
        return set()
    text = (Path(questie_root) / "Database/Corrections/QuestieQuestBlacklist.lua").read_text()
    m = re.search(r"local questsToBlacklist = \{(.*?)\n    \}\n", text, re.S)
    out = set()
    for qid, val in re.findall(r"^\s*\[(\d+)\]\s*=\s*([^\n]*?),?\s*(?:--.*)?$", m.group(1), re.M):
        val = val.strip().rstrip(",")
        if val == "true" or val == "Expansions.Current ~= Expansions.Wotlk":
            out.add(int(qid))
    return out


RAID_NAMES = ("MOLTEN_CORE", "ONYXIA", "BLACKWING_LAIR", "ZUL_GURUB", "AHN_QIRAJ", "RUINS_OF_AHN", "TEMPLE_OF_AHN", "NAXXRAMAS")


def zone_kinds(root):
    """Zone ID -> "dungeon" | "raid" | "pvp" from the section comments in QuestieDB enum/zones.lua."""
    text = (root / "src/corrections/enum/zones.lua").read_text()
    kinds, section = {}, None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            low = stripped.lower()
            if "classic battlegrounds" in low or "forever: battleground" in low:
                section = "pvp"
            elif "classic dungeons and raids" in low or "forever: instance areas" in low:
                section = "inst"
            elif stripped.startswith("-- ") and len(stripped) > 3 and not stripped.startswith("-- ["):
                section = None if any(w in low for w in ("outdoor", "world", "burning crusade", "wrath", "cataclysm", "mists", "season of discovery", "forever:", "areatable", "prototypes", "retain")) else section
            continue
        m = re.match(r"\s*([A-Z_0-9]+)\s*=\s*(\d+)\s*,", line)
        if m and section:
            name, zid = m.group(1), int(m.group(2))
            kinds[zid] = "pvp" if section == "pvp" else ("raid" if any(r in name for r in RAID_NAMES) else "dungeon")
    # Lochy, które baza questów oznacza starszymi numerami obszarów (EXTRA_ZONES)
    kinds.update({1517: "dungeon", 978: "dungeon", 1717: "dungeon"})
    return kinds


def load_quest_xp(root):
    """QuestieDB support/Forever/QuestXP: {questId: [questLevel, baseXP]} (classic base + traces)."""
    xp = {}
    folder = root / "support/Forever/QuestXP"
    for name in ("xpDB-classic.lua", "xpDB-traces.lua"):
        f = folder / name
        if not f.exists():
            continue
        for qid, lvl, val in re.findall(r"^\s*(?:QuestXP\.db)?\[(\d+)\]\s*=\s*\{\s*(-?\d+)\s*,\s*(\d+)\s*\}", f.read_text(), re.M):
            xp[int(qid)] = [int(lvl), int(val)]
    return xp


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    blacklist = load_blacklist(sys.argv[3] if len(sys.argv) > 3 else None)
    sym = build_symbols(root)
    quests, rq, quest_base = load_entity(root, sym, "Quest", "classicQuestFixes.lua", "foreverBaseQuest.lua",
                             "foreverQuestTraces.lua", "foreverQuestFixes.lua")
    rep = load_correction(root / "src/corrections/Forever/legacy/classicQuestReputationFixes.lua", sym)
    merge(quests, rep)
    npcs, rn, _ = load_entity(root, sym, "Npc", "classicNPCFixes.lua", "foreverBaseNpc.lua",
                           "foreverNpcTraces.lua", "foreverNPCFixes.lua")
    objs, ro, _ = load_entity(root, sym, "Object", "classicObjectFixes.lua", "foreverBaseObject.lua",
                           "foreverObjectTraces.lua", "foreverObjectFixes.lua")
    items, ri, _ = load_entity(root, sym, "Item", "classicItemFixes.lua", "foreverBaseItem.lua",
                            "foreverItemTraces.lua", "foreverItemFixes.lua")
    print(json.dumps({"quest": rq, "npc": rn, "object": ro, "item": ri}, indent=1), file=sys.stderr)

    quest_xp = load_quest_xp(root)
    reward_items = {}
    for iid, r in items.items():
        for qid in seq(r.get(6)):
            if isinstance(qid, int):
                reward_items.setdefault(qid, []).append(iid)
    print(f"quest xp entries={len(quest_xp)} quests with item rewards={len(reward_items)}", file=sys.stderr)

    zone_names = {}
    for k, v in sym["zoneIDs"].items():
        zone_names.setdefault(v, NAME_FIXES.get(pretty(k), pretty(k)))
    zone_names.update(EXTRA_ZONES)
    sort_names = {v: pretty(k) for k, v in sym["sortKeys"].items()}
    faction_names = {v: pretty(k) for k, v in sym["factionIDs"].items()}

    used_npc, used_obj, used_item = set(), set(), set()
    q_out = {}
    for qid, r in sorted(quests.items()):
        name = r.get(1)
        if not isinstance(name, str) or not name or qid in blacklist:
            continue
        sb = r.get(2) or {}
        fb = r.get(3) or {}
        obj = r.get(10) or {}
        rec = {
            "n": name,
            "lvl": r.get(5) or 0,
            "req": r.get(4) or 0,
            "races": r.get(6) or 0,
            "cls": r.get(7) or 0,
            "z": r.get(17) or 0,
            "txt": seq(r.get(8)),
            "sN": seq(sb.get(1)) if isinstance(sb, dict) else [],
            "sO": seq(sb.get(2)) if isinstance(sb, dict) else [],
            "sI": seq(sb.get(3)) if isinstance(sb, dict) else [],
            "eN": seq(fb.get(1)) if isinstance(fb, dict) else [],
            "eO": seq(fb.get(2)) if isinstance(fb, dict) else [],
            "pre": seq(r.get(12)), "pre1": seq(r.get(13)),
            "next": r.get(22) or 0,
            "excl": seq(r.get(16)),
            "rep": [seq(x) for x in seq(r.get(26)) if isinstance(x, dict)],
            "flags": r.get(24) or 0,
            "qf": r.get(23) or 0,
            "skill": seq(r.get(18)),
            "bc": r.get(27) or 0,
            "fv": 0 if qid in quest_base else 1,
            "xp": quest_xp.get(qid, []),
            "rw": sorted(reward_items.get(qid, [])),
        }
        objs_list = []
        if isinstance(obj, dict):
            for slot, kind in ((1, "npc"), (2, "obj"), (3, "item")):
                for o in seq(obj.get(slot)):
                    if isinstance(o, dict):
                        o = seq(o)
                        if o and isinstance(o[0], int):
                            objs_list.append([kind, o[0], o[1] if len(o) > 1 and isinstance(o[1], str) else None])
            for k in seq(obj.get(5)):
                if isinstance(k, dict):
                    k = seq(k)
                    if len(k) > 1 and isinstance(k[1], int):
                        objs_list.append(["npc", k[1], k[2] if len(k) > 2 and isinstance(k[2], str) else None])
            rep_obj = obj.get(4)
            if isinstance(rep_obj, dict):
                rr = seq(rep_obj)
                if len(rr) >= 2:
                    objs_list.append(["rep", rr[0], rr[1]])
        rec["obj"] = objs_list
        for o in objs_list:
            {"npc": used_npc, "obj": used_obj, "item": used_item}.get(o[0], set()).add(o[1])
        used_npc.update(rec["sN"] + rec["eN"])
        used_obj.update(rec["sO"] + rec["eO"])
        used_item.update(rec["sI"])
        used_item.update(rec["rw"])
        rec = {k: v for k, v in rec.items() if v not in (0, [], None)}
        rec["n"] = name
        q_out[qid] = rec

    def ent(db, ids, spawn_idx, extra=False):
        out = {}
        for i in sorted(x for x in ids if isinstance(x, int)):
            r = db.get(i)
            if not r or not isinstance(r.get(1), str):
                continue
            e = {"n": r[1]}
            if extra:
                for key, idx in (("c", 12), ("sc", 13), ("il", 9), ("rl", 10)):
                    v = r.get(idx)
                    # klasa/podklasa 0 to prawdziwe wartości (konsumpcyjne, biżuteria) – nie pomijać
                    if isinstance(v, int) and (v or key in ("c", "sc")):
                        e[key] = v
            if spawn_idx:
                s = first_spawn(r.get(spawn_idx))
                if s: e["s"] = s
            if spawn_idx == 7 and r.get(13) in ("A", "H", "AH"):
                e["f"] = r[13]  # NPC przyjazny dla: A (Przymierze), H (Horda), AH (obu)
            out[i] = e
        return out

    result = {
        "meta": {"source": "Questie/QuestieDB (Forever flavor)", "quests": len(q_out),
                 "blacklisted": len(blacklist), "questiedb": sys.argv[4] if len(sys.argv) > 4 else ""},
        "zones": {**{str(k): v for k, v in zone_names.items()}},
        "zoneKinds": {str(k): v for k, v in zone_kinds(root).items()},
        "sorts": {str(k): v for k, v in sort_names.items()},
        "factions": {str(k): v for k, v in faction_names.items()},
        "quests": q_out,
        "npcs": ent(npcs, used_npc, 7),
        "objects": ent(objs, used_obj, 4),
        "items": ent(items, used_item, None, extra=True),
    }
    plain = json.loads(json.dumps(to_plain_root(result)))
    out.write_text(json.dumps(plain, ensure_ascii=False, separators=(",", ":")))
    print(f"quests={len(q_out)} npcs={len(result['npcs'])} objects={len(result['objects'])} items={len(result['items'])}", file=sys.stderr)


def to_plain_root(v):
    if isinstance(v, dict):
        return {str(k): to_plain_root(x) for k, x in v.items()}
    if isinstance(v, list):
        return [to_plain_root(x) for x in v]
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
