#!/usr/bin/env python3
"""Detect quest chains in data/forever-db.json and annotate quests in place.

A chain is a series of quests linked by prerequisites (`pre`, `pre1`) or by `next`
(nextQuestInChain). Each quest gets one *primary parent*:
  * prerequisites from `pre` (all required) and `pre1` (one of) are candidates;
  * quests with the same name inside one `pre1` list are faction/race variants of a single
    step and are merged into one node (e.g. "The Great Outdoors" x7);
  * a `pre1` list of 3+ *different* quests from other zones is a gate ("finish any starting
    quest"), not a chain link, and is ignored;
  * without prerequisites, a quest whose `next` points here is the parent;
  * a parent in the same zone is preferred.
The chain is identified by its first quest (root); step = position along the parent path.
Only series of 2+ quests count as chains.

Adds to each chained quest: "ch" (root quest id) and "st" (step, 1-based).
Adds top-level "chains": {root: {"n": name, "len": max step, "size": quest count}}.
"""
import collections
import json
import sys
from pathlib import Path

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data/forever-db.json"
db = json.loads(path.read_text())
Q = {int(k): v for k, v in db["quests"].items()}

# --- variant groups (same-name quests listed together in a pre1 list)
group = {}
def rep(i):
    while group.get(i, i) != i:
        group[i] = group.get(group[i], group[i])
        i = group[i]
    return i
for q in Q.values():
    by_name = collections.defaultdict(list)
    for p in q.get("pre1", []):
        if p in Q:
            by_name[Q[p]["n"]].append(p)
    for ids in by_name.values():
        for other in ids[1:]:
            a, b = rep(ids[0]), rep(other)
            if a != b:
                group[max(a, b)] = min(a, b)

next_of = collections.defaultdict(set)
for i, q in Q.items():
    n = q.get("next")
    if n in Q and n != i:
        next_of[n].add(i)

members = collections.defaultdict(list)
for i in Q:
    members[rep(i)].append(i)

def candidates(i, me):
    q = Q[i]
    cand = {rep(p) for p in q.get("pre", []) if p in Q}
    alt = {rep(p) for p in q.get("pre1", []) if p in Q}
    gate = len({Q[a]["n"] for a in alt}) >= 3 and not any(Q[a].get("z") == q.get("z") for a in alt)
    if not gate:
        cand |= alt
    cand.discard(me)
    if not cand:
        cand = {rep(p) for p in next_of.get(i, ())} - {me}
    return cand

def parent(me):
    """Parent of a node (a quest or a group of same-name variants)."""
    per_member = [candidates(i, me) for i in members[me]]
    nonempty = [c for c in per_member if c]
    if not nonempty:
        return None
    # Variants reached from different places (e.g. one per race) start a shared chain
    if len(members[me]) > 1 and len({frozenset(c) for c in nonempty}) > 1:
        return None
    cand = set().union(*nonempty)
    zone = Q[me].get("z")
    same = [c for c in cand if Q[c].get("z") == zone]
    return min(same or cand)

P = {i: parent(i) for i in members}
memo = {}
def root_depth(start):
    path_, seen, cur = [], set(), start
    while cur is not None and cur not in memo and cur not in seen:
        seen.add(cur)
        path_.append(cur)
        cur = P[cur]
    if cur is not None and cur in memo:
        r, d = memo[cur]
    else:  # reached a quest without parent, or a cycle: the last quest on the path is the root
        r, d = path_[-1], 0
    for node in reversed(path_):
        d += 1
        memo[node] = (r, d)

for i in Q:
    if rep(i) == i and i not in memo:
        root_depth(i)
for i in Q:  # variants share their representative's position
    memo[i] = memo[rep(i)]

series = collections.defaultdict(list)
for i, (r, d) in memo.items():
    series[r].append(i)

chains = {}
for q in Q.values():
    q.pop("ch", None)
    q.pop("st", None)
for r, members in series.items():
    steps = {memo[m][1] for m in members}
    if len(members) < 2 or len(steps) < 2:
        continue
    chains[r] = {"n": Q[r]["n"], "len": max(steps), "size": len(members)}
    for m in members:
        Q[m]["ch"], Q[m]["st"] = r, memo[m][1]

db["quests"] = {str(k): v for k, v in sorted(Q.items())}
db["chains"] = {str(k): v for k, v in chains.items()}
path.write_text(json.dumps(db, ensure_ascii=False, separators=(",", ":")))
sizes = sorted((c["size"] for c in chains.values()), reverse=True)
print(f"chains={len(chains)} quests_in_chains={sum(sizes)} of {len(Q)} largest={sizes[:8]}", file=sys.stderr)
