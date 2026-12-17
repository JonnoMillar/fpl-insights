"""A small JSON summary for the Claude phone widget, served as widget.json.

The widget runs on the phone and may fetch at most 512 KB per request, so it
cannot read bootstrap-static (1.8 MB) or this page (6+ MB). This file carries
only what the widget shows: the next move, the captain, flagged players in the
squad and owned players close to a price change. Everything here is already
computed by dashboard.build; nothing new is decided.
"""

from datetime import datetime, timezone

MAX_FLAGS = 8
MAX_PRICES = 6


def _flag(report, in_xi):
    el = report.element
    status, chance = el.get("status") or "a", el.get("chance_of_playing_next_round")
    if status == "a" and (chance is None or chance >= 100):
        return None
    return {"name": el["web_name"], "status": status, "chance": chance,
            "news": (el.get("news") or "")[:90], "xi": in_xi}


def _move(move):
    out, incoming = move["out"], move["in"]
    out_el = getattr(out, "element", out)
    return {"out": out_el["web_name"], "in": incoming["web_name"]}


def export(ctx, next_gw, action, captains, xi, bench, price_watch, now=None):
    """The widget's feed: plain JSON, a few KB."""
    now = now or datetime.now(timezone.utc)
    action = action or {}
    event = next((ev for ev in ctx.events if ev["id"] == next_gw), None) if next_gw else None

    flags = [f for f in [_flag(r, True) for r in xi] + [_flag(r, False) for r in bench] if f]
    # Starters first, then the least likely to play.
    flags.sort(key=lambda f: (not f["xi"], f["chance"] if f["chance"] is not None else -1))

    prices = []
    for kind, direction in (("risers", "up"), ("fallers", "down")):
        for row in (price_watch or {}).get(kind, []):
            if row.get("owned_by_you"):
                prices.append({"name": row["name"], "dir": direction,
                               "pct": round(row["pct"]), "price": row["price"]})
    prices.sort(key=lambda p: -abs(p["pct"]))

    cap = (captains or {}).get("owned")
    opp = (cap or {}).get("opp") or {}
    gain = action.get("projected_gain")
    return {
        "v": 1,
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gw": next_gw,
        "deadline": event.get("deadline_time") if event else None,
        "action": {
            "label": action.get("label"),
            "gain": round(gain, 1) if isinstance(gain, (int, float)) else None,
            "chip": action.get("chip"),
            "moves": [_move(m) for m in action.get("moves", [])],
        },
        "captain": ({"name": cap["name"], "opp": opp.get("short"), "home": opp.get("home"),
                     "xp": round(cap["xp"], 1) if isinstance(cap.get("xp"), (int, float)) else None}
                    if cap else None),
        "flags": flags[:MAX_FLAGS],
        "prices": prices[:MAX_PRICES],
    }
