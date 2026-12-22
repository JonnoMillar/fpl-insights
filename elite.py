#!/usr/bin/env python3
"""
What the top 10,000 managers own.

FPL's global league (id 314) is public and ranked, so a random sample of its
top 10,000 can be read like a mini-league rival.

Picking today's leaders and reading the squads that put them there flatters
whoever just scored. So the sample is saved once a gameweek is finished, and
its squads are read after the next deadline. Squads do not change after a
deadline, so both the sample and the counts live in top10k.json and are only
fetched once a gameweek.
"""

import json
import math
import random
from pathlib import Path

import analysis
import fplapi

OVERALL_LEAGUE = 314
PAGE = 50
COHORT_RANK = 10_000
SAMPLE_SIZE = 1_000
MIN_SHARE = 0.8          # of the sample that must be readable to publish
MAX_STREAK = 5           # failures in a row before giving up on the API
STATE_PATH = Path(__file__).with_name("top10k.json")


def season_key(ctx):
    """The year the season started, so last season's state is never reused."""
    return (ctx.events[0].get("deadline_time") or "")[:4] if ctx.events else ""


def sample_cohort(size, gw, ttl=0):
    """`size` random entry ids from the current top COHORT_RANK."""
    ranks = random.Random(gw).sample(range(COHORT_RANK), min(size, COHORT_RANK))
    pages = {}
    for r in ranks:
        pages.setdefault(r // PAGE + 1, []).append(r % PAGE)
    ids = []
    for page, slots in sorted(pages.items()):
        rows = fplapi.league_standings(OVERALL_LEAGUE, page=page, ttl=ttl)["standings"]["results"]
        ids.extend(rows[i]["entry"] for i in slots if i < len(rows))
    return ids


def read_squads(ids, gw, ttl=fplapi.DEFAULT_TTL):
    """Ownership, captaincy and chip counts across `ids`, or None when too
    few squads could be read to stand for the sample."""
    owned, captained, chips, ok, streak = {}, {}, {}, 0, 0
    for i, entry_id in enumerate(ids, 1):
        try:
            data = fplapi.entry_picks(entry_id, gw, ttl=ttl)
        except fplapi.FplError:
            streak += 1
            if streak >= MAX_STREAK:
                return None
            continue
        streak = 0
        ok += 1
        chip = data.get("active_chip")
        if chip:
            chips[chip] = chips.get(chip, 0) + 1
        for p in data.get("picks", []):
            key = str(p["element"])
            owned[key] = owned.get(key, 0) + 1
            if p["is_captain"]:
                captained[key] = captained.get(key, 0) + 1
        if i % 200 == 0:
            print(f"[top10k] read {i}/{len(ids)} squads")
    if not ok or ok < MIN_SHARE * len(ids):
        return None
    return {"n": ok, "owned": owned, "captained": captained, "chips": chips}


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(path, state):
    path.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")


def update(ctx, size=SAMPLE_SIZE, path=None, ttl=fplapi.DEFAULT_TTL):
    """Bring the saved state up to date and return its latest counts (or None).

    Order matters: the saved sample is read for the new gameweek before it is
    replaced by one drawn from that gameweek's final ranks."""
    path = path or STATE_PATH
    state = load(path)
    if state.get("season") != season_key(ctx):
        state = {"season": season_key(ctx)}
    gw = ctx.last_event_with_picks()

    def count():
        cohort = state.get("cohort")
        if not cohort or (state.get("result") or {}).get("gw", 0) >= gw:
            return
        found = read_squads(cohort["ids"], gw, ttl=ttl)
        if found:
            state["result"] = {"gw": gw, "cohort_gw": cohort["gw"], **found}
            _save(path, state)

    count()
    final = any(ev["id"] == gw and ev.get("finished") and ev.get("data_checked")
                for ev in ctx.events)
    if final and (state.get("cohort") or {}).get("gw", 0) < gw:
        ids = sample_cohort(size, gw)
        if len(ids) >= MIN_SHARE * size:
            state["cohort"] = {"gw": gw, "ids": ids}
            _save(path, state)
            count()     # first run only: nothing to show until now
    return state.get("result")


def margin_of_error(n, confidence_z=1.96):
    """Worst-case 95% margin for a proportion, in percentage points."""
    return 100 * confidence_z * math.sqrt(0.25 / n) if n else 100.0


def compare(ctx, squad_ids, result, limit=12):
    """Top-10k ownership next to overall ownership, and where you differ."""
    if not result:
        return None
    n = result["n"]
    moe = margin_of_error(n)
    mine = set(squad_ids)
    owned = {int(k): v for k, v in result["owned"].items()}
    captained = {int(k): v for k, v in result["captained"].items()}

    rows = []
    for pid in set(owned) | mine:
        el = ctx.players.get(pid)
        if not el:
            continue
        pct = round(100.0 * owned.get(pid, 0) / n)
        overall = round(analysis.f(el.get("selected_by_percent")))
        rows.append({
            "id": pid,
            "name": el["web_name"],
            "team": ctx.team_name(el["team"]),
            "pos": ctx.pos(el),
            "price": el["now_cost"] / 10.0,
            "elite": pct,
            "overall": overall,
            "edge": pct - overall,
            "captain_pct": 100.0 * captained.get(pid, 0) / n,
            "mine": pid in mine,
        })
    rows.sort(key=lambda r: (-r["elite"], r["name"]))
    # A gap inside twice the margin of error could be sampling noise.
    signal = lambda r: abs(r["edge"]) >= 2 * moe
    return {
        "managers": n,
        "moe": moe,
        "event": result["gw"],
        "cohort_event": result["cohort_gw"],
        "rows": rows,
        "most_owned": rows[:limit],
        "elite_edge": sorted(
            (r for r in rows if not r["mine"] and r["edge"] > 0 and signal(r)),
            key=lambda r: -r["edge"],
        )[:limit],
        "against": sorted(
            (r for r in rows if r["mine"] and r["edge"] < 0 and signal(r)),
            key=lambda r: r["edge"],
        )[:limit],
        "captains": sorted(
            (r for r in rows if r["captain_pct"] >= 1), key=lambda r: -r["captain_pct"]
        )[:4],
        "chips": {k: round(100.0 * v / n) for k, v in result["chips"].items()},
    }
