"""How likely a player is to start, and how long he plays.

The one place the page decides this, for the squad and for transfer targets,
for the next gameweek and for later ones. Fitted on every 2025/26 gameweek
and checked on 2026/27 GW1-18 (docs/audits/2027-01-01-model-review.md):

* A predicted starter starts about 84% of the time, not 92%, and plays about
  82 minutes when he does, not 90. Recent minutes say as much as the
  predicted line-up, and the two together beat either alone.
* A man ruled out starts one match in ten the week after, and about one in
  three five weeks later - far short of walking straight back in.
* A match missed through injury or a ban is not a match he was dropped for.
  Regulars who were passed fit started 84-87% of the next two, where counting
  the absence against them said 68-71%. FPL keeps no history of its injury
  flags, so each build records them in availability.json.
"""
import json
import math
from dataclasses import dataclass
from pathlib import Path

# How fast old matches stop counting: each one back is worth 0.7 of the next.
RECENCY = 0.7
# How fast this week's role stops describing a later one, in gameweeks.
ROLE_FADE = 3.0

# Log-odds of starting. The second number in each pair applies in full to the
# next gameweek and fades with ROLE_FADE.
BASE = (-1.0, -0.95)
RECENT = (1.89, 2.57)        # x recent share of minutes, 0-1
RULED_OUT = (0.37, -3.72)    # FPL gives him no chance of playing next
DOUBT = -2.36                # x chance of missing out, fading
# A man not being used at all is further from the side than his share of
# minutes says: he starts about 3% of the time, and 15% even when a predicted
# line-up names him. Applies below UNUSED_BELOW, in full at zero.
UNUSED, UNUSED_BELOW = -1.6, 0.1
# Next gameweek, once a line-up is predicted for his club.
LINEUP_BASE, LINEUP_NAMED, LINEUP_HISTORY = -0.87, 1.83, 0.62

# Minutes in a match he starts, and the chance of seeing out the hour.
START_MINUTES = {"GKP": 89.6, "DEF": 85.0, "MID": 80.0, "FWD": 78.5}
REACHES_60 = {"GKP": 0.995, "DEF": 0.947, "MID": 0.912, "FWD": 0.915}
START_MINUTES_PRIOR = 5      # starts' worth of weight on the position average

CAMEO_CHANCE = 0.5           # comes on, given he does not start
CAMEO_KEEPER = 0.05
CAMEO_MINUTES = 19.0


@dataclass(frozen=True)
class PlayingTime:
    start: float          # chance he starts
    start_minutes: float  # minutes in a match he starts
    p60: float            # chance he starts and plays an hour
    cameo: float          # chance he comes off the bench

    @property
    def minutes(self):
        return self.start * self.start_minutes + self.cameo * CAMEO_MINUTES


def _sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z))


def recent_share(minutes):
    """Share of recent matches played, latest counting most. Oldest first."""
    weight, total, seen = 1.0, 0.0, 0.0
    for m in reversed(minutes):
        total += weight * min(1.0, m / 90.0)
        seen += weight
        weight *= RECENCY
    return total / seen if seen else 0.0


def start_chance(recent, chance=None, predicted=None, lead=0):
    """Chance of starting `lead` gameweeks after the next one.

    `chance` is FPL's chance of playing next round (None means no doubt) and
    `predicted` whether the line-up feed names him (None means it is silent)."""
    fit = 1.0 if chance is None else chance / 100.0
    out = fit <= 0
    if out and lead <= 0:
        return 0.0
    fade = math.exp(-max(0, lead) / ROLE_FADE)
    z = (BASE[0] + BASE[1] * fade + (RECENT[0] + RECENT[1] * fade) * recent
         + ((RULED_OUT[0] + RULED_OUT[1] * fade) if out else DOUBT * (1 - fit) * fade))
    z += UNUSED * max(0.0, 1 - recent / UNUSED_BELOW)
    if lead <= 0 and predicted is not None:
        z = LINEUP_BASE + LINEUP_NAMED * bool(predicted) + LINEUP_HISTORY * z
    return _sigmoid(z)


def _matches(el, ctx):
    """[(minutes, started)] for each match his club has played, oldest first."""
    log = getattr(ctx, "match_log", None)
    if log:
        return log.get(el["id"], [])
    # No match log (the source failed, or no football yet): spread his season
    # totals evenly over the matches his club has played.
    starts, minutes = el.get("starts") or 0, el.get("minutes") or 0
    played = sum(1 for fx in getattr(ctx, "fixtures", ()) if ctx._is_played(fx)
                 and el["team"] in (fx["team_h"], fx["team_a"]))
    played = max(played, starts, math.ceil(minutes / 90.0))
    if not played:
        return None
    return [(minutes / played, i < starts) for i in range(played)]


def estimate(el, ctx, gw=None):
    """PlayingTime for one player in one gameweek (the next by default)."""
    pos = ctx.pos(el)
    upcoming = ctx.next_event() if hasattr(ctx, "next_event") else None
    lead = max(0, gw - upcoming) if gw and upcoming else 0
    matches = _matches(el, ctx)
    chance = el.get("chance_of_playing_next_round")
    # Before a ball is kicked nobody has a role: a coin flip, which the
    # predicted line-up then moves.
    recent = 0.5 if matches is None else recent_share([m for m, _s in matches])
    start = start_chance(recent, chance, ctx.is_predicted(el), lead)

    # Season totals give a fair average when there is no log, but the log is
    # exact: minutes in the matches he started, not minutes over starts.
    log = getattr(ctx, "match_log", None)
    if log:
        begun = [min(90.0, m) for m, s in matches if s]
    else:
        n = el.get("starts") or 0
        begun = [min(90.0, (el.get("minutes") or 0) / n)] * n if n else []
    usual = START_MINUTES.get(pos, 80.0)
    start_minutes = ((sum(begun) + usual * START_MINUTES_PRIOR)
                     / (len(begun) + START_MINUTES_PRIOR))

    if chance == 0 and lead == 0:
        cameo = 0.0
    else:
        cameo = (1 - start) * (CAMEO_KEEPER if pos == "GKP" else CAMEO_CHANCE)
        last = [m for m, _s in (matches or [])[-5:]]
        # A man who has not been getting on at all is not a cameo in waiting.
        used = sum(m > 0 for m in last) / len(last) if last else (0.0 if matches == [] else 1.0)
        cameo *= min(1.0, 0.3 + 0.9 * used)
    return PlayingTime(start, start_minutes,
                       start * min(1.0, REACHES_60.get(pos, 0.92) * start_minutes / usual),
                       cameo)


ABSENCES_PATH = Path(__file__).with_name("availability.json")


def _ruled_out(el):
    """Injured, banned or ineligible, or FPL rates him 25% or less to play."""
    chance = el.get("chance_of_playing_next_round")
    return el.get("status") in ("i", "s", "n") or (chance is not None and chance <= 25)


def record_absences(ctx, path=ABSENCES_PATH):
    """Save who is ruled out of the next gameweek; return {gw: {player ids}}.

    The last build before a deadline has the final word on that gameweek.
    Committed with the page (see build.yml), like price_history.json."""
    season = (ctx.events[0].get("deadline_time") or "")[:4] if ctx.events else ""
    try:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
        weeks = saved["out"] if saved["season"] == season else {}
    except (OSError, ValueError, KeyError, TypeError):
        weeks = {}
    gw = ctx.next_event()
    if gw:
        weeks[str(gw)] = sorted(pid for pid, el in ctx.players.items() if _ruled_out(el))
        try:
            Path(path).write_text(json.dumps({"season": season, "out": weeks},
                                             separators=(",", ":")), encoding="utf-8")
        except OSError as ex:
            print(f"[availability] could not save: {ex}")
    return {int(w): set(ids) for w, ids in weeks.items()}


def match_log(ctx, live, absences=None):
    """{player id: [(minutes, started)]} from scout.season_live's rows.

    A match still to be played is not a match he missed, so rows are kept
    only for gameweeks in which his club has played - or he has, for someone
    who has since changed clubs. Nor is one he was ruled out of (`absences`,
    from record_absences), once he is available again; while he is still out,
    how long he has been gone says how far off he is."""
    absences = absences or {}
    played = set()
    for fx in ctx.fixtures:
        if fx.get("event") and ctx._is_played(fx):
            played.update(((fx["team_h"], fx["event"]), (fx["team_a"], fx["event"])))
    out = {}
    for pid, rows in live.items():
        el = ctx.players.get(pid)
        if el:
            out[pid] = [(r["minutes"], r["status"] == "started") for r in rows
                        if r["minutes"] or ((el["team"], r["gw"]) in played and not (
                            pid in absences.get(r["gw"], ())
                            and el.get("chance_of_playing_next_round") != 0))]
    return out
