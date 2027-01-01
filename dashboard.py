#!/usr/bin/env python3
"""
Renders the squad and mini-league reports as a single self-contained HTML page.

This module assembles the page: build() gathers the data and the cards, render()
wraps them in the shell. The cards live in one module per tab (cards_squad,
cards_planning, cards_league, cards_scout), and the styles and page script in
dashboard.css and dashboard.js.

The look is specified in docs/design.md: purple, night, green, white and a
paper ground; Noto Sans only, tabular figures everywhere; the generated icon
set as one embedded sprite; player cut-outs standing on coloured cards. Two
constraints worth keeping in mind when editing:

* Nothing means something by hue alone. A gain carries its sign or arrow, a
  state changes fill, weight or shape, and a fixture pill prints the opponent
  and the number.
* Green is a fill, never type on white: #00ff87 is about 1.3:1 there.
"""

import base64
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import analysis
import captaincy
import chips
import fplapi
import pulse
import cards_top10k
import elite
import ffs
import components
import odds
import next_action
import next_squad
import planner
import playerprofile
import playing_time
import scout
import season
import ticker
import transfers
import widget_feed
from analysis import f
from cards_common import LOGO_SVG, e, hook, icon, script_json
from cards_squad import team_news, pick_team_pitch, pitch, squad_table
from cards_planning import (captaincy_card, chip_planner_card,
    price_watch_card)
from cards_season import season_section
from cards_league import (chips_table, differential_card,
    differential_watchlist, differential_watchlist_card, league_position_card,
    league_position_series, league_table, rival_returns, rival_returns_window,
    rivals_card, template_pitch, template_xi, your_differentials)
from cards_scout import scout_section
from cards_plan import plan_card, plan_kits


CSS = (Path(__file__).with_name("dashboard.css")).read_text(encoding="utf-8")

KEEP_JS = (Path(__file__).with_name("keep.js")).read_text(encoding="utf-8")
PROFILE_JS = (Path(__file__).with_name("profile.js")).read_text(encoding="utf-8")
CAPTAINCY_JS = (Path(__file__).with_name("captaincy.js")).read_text(encoding="utf-8")
LEAGUECHART_JS = (Path(__file__).with_name("leaguechart.js")).read_text(encoding="utf-8")
TICKER_JS = (Path(__file__).with_name("ticker.js")).read_text(encoding="utf-8")
SCOUT_JS = (Path(__file__).with_name("scout.js")).read_text(encoding="utf-8")
PLANVIEW_JS = (Path(__file__).with_name("planview.js")).read_text(encoding="utf-8")

JS = (Path(__file__).with_name("dashboard.js")).read_text(encoding="utf-8")

# The generated icon set, packed by scripts/pack_icons.py into one sprite and
# embedded so the page stays self-contained (CSS masks will not load a file://
# image). A missing sheet leaves the icons blank, never the page.
_ASSETS = Path(__file__).with_name("assets")
try:
    ICON_CSS = (":root{--ico-sheet:url(data:image/png;base64,"
                + base64.b64encode((_ASSETS / "icons.png").read_bytes()).decode("ascii")
                + ")}" + (_ASSETS / "icons.css").read_text(encoding="utf-8"))
except OSError:
    ICON_CSS = ""

# Inline rather than a file so the page stays self-contained: it works opened
# from disk, and the body-only artifact the live site serves carries it too.
# Link previews need an absolute image URL, so this points at the deployed
# copy of docs/og.png (Vercel serves the repo root as static files).
SITE_URL = "https://fpl-insights-jm.vercel.app"
SOCIAL_META = (
    '<meta name="description" content="Expected goals, bookmaker odds and '
    'fixture strength for a Fantasy Premier League squad, turned into '
    'captain, transfer and chip decisions.">'
    '<meta property="og:type" content="website">'
    '<meta property="og:title" content="FPL Insights">'
    '<meta property="og:description" content="The numbers behind the points: '
    'expected goals, odds and fixtures turned into FPL decisions.">'
    f'<meta property="og:image" content="{SITE_URL}/docs/og.png">'
    '<meta property="og:image:width" content="1200">'
    '<meta property="og:image:height" content="630">'
    '<meta name="twitter:card" content="summary_large_image">'
)
FAVICON = (
    '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,' + quote(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="8" fill="#00ff87"/>'
        '<g transform="translate(5 9.2) scale(.22)" fill="#37003c">'
        '<path d="M0 62V0H100V62H90V10H10V62Z"/>'
        '<path d="M16.5 40H34.5V62H16.5ZM41 32H59V62H41ZM65.5 20H83.5V62H65.5Z"/></g>'
        '</svg>') + '">'
)


def compact_rank(n):
    """Ranks run to eight figures, and no headline needs all of them."""
    n = abs(int(n))
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}m".replace(".0m", "m")
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return f"{n:,}"


def next_week_line(ctx, xi, eps, next_gw):
    """The forward-looking counterpart to week_verdict, for Pick team.

    The same sentence a manager would say out loud, pointed the other way:
    what the eleven is projected to score, where most of it is expected to
    come from, and the one thing that could stop it. Anyone in the eleven
    left out of a published side is that thing, and it leads if it exists -
    a projection is worth nothing if the man carrying it is on the bench."""
    xi_ids = {r.element["id"] for r in xi}
    picked = [(r, ep) for r, ep in (eps or []) if r.element["id"] in xi_ids]
    if not picked:
        return ""
    total = sum(ep["total"] for _r, ep in picked)
    lead_r, lead_ep = max(picked, key=lambda x: x[1]["total"])
    where = "at home to" if lead_ep["home"] else "away at"
    line = (f"Gameweek {next_gw}: this eleven projects "
            f"<b>{total:.1f}</b>, the biggest single piece of it "
            f"{e(lead_r.name)} {where} {e(lead_ep['opponent'])}.")

    benched = [e(r.name) for r in xi if ctx.is_predicted(r.element) is False]
    if benched:
        who = benched[0] if len(benched) == 1 else (
            ", ".join(benched[:-1]) + " and " + benched[-1])
        verb = "is" if len(benched) == 1 else "are"
        line += (f" {who} {verb} not in a predicted eleven, so that number "
                 f"is soft until the team news lands.")
    return line


def week_verdict(ctx, gw, squad_ids, captain_id, points, average, pending):
    """The one figure that explains the week, under the score.

    The score card already shows the points, the average and the gap, so
    this adds only what they cannot: who is still to play while the round
    runs; once it is over, the heavily-owned haul you did not have, or the
    armband against the crowd's."""
    ev = next((x for x in ctx.events if x["id"] == gw), None)
    if not ev or not points:
        return ""

    if pending:
        who = ", ".join(e(n) for n in pending[:3]) + ("&hellip;" if len(pending) > 3 else "")
        return f"<b>{len(pending)}</b> to play &middot; {who}"

    if not average:
        return ""
    # A miss counts only when enough managers owned him that not owning him
    # was a decision rather than bad luck.
    top = (ev.get("top_element_info") or {})
    tid, tpts = top.get("id"), top.get("points")
    if tid and tid not in squad_ids and tpts:
        el = ctx.players.get(tid)
        owned = f(el.get("selected_by_percent")) if el else 0
        if el and owned >= 15:
            return (f"Missed {e(el['web_name'])} <b>{tpts}</b> &middot; "
                    f"<b>{owned:.0f}%</b> own")

    cap = ctx.players.get(captain_id)
    if cap:
        cpts = cap.get("event_points") or 0
        most = ctx.players.get(ev.get("most_captained"))
        if most and most["id"] != captain_id and (most.get("event_points") or 0) > cpts:
            return (f"C {e(cap['web_name'])} <b>{cpts}</b> &middot; crowd's "
                    f"{e(most['web_name'])} <b>{most['event_points']}</b>")
        return f"C {e(cap['web_name'])} <b>{cpts * 2}</b>"
    return ""


def next_opponent(ctx, team_id, gw, badges):
    """The club's single fixture in gameweek gw: who, where, and the crest."""
    fxs = [fx for fx in ctx.fixtures
           if fx.get("event") == gw and team_id in (fx["team_h"], fx["team_a"])]
    if len(fxs) != 1:
        return None
    fx = fxs[0]
    home = fx["team_h"] == team_id
    opp = fx["team_a"] if home else fx["team_h"]
    return {"name": ctx.teams[opp]["name"], "short": ctx.team_name(opp),
            "home": home, "crest": badges.get(opp)}


def player_figures(ctx, el, gw, proj=None, market=None):
    """Form, one chance figure for the position and the next three
    fixtures' mean rating (the page's 0-10 scale, higher is better): the
    "why" behind a suggested signing."""
    attack = ctx.pos(el) in ("MID", "FWD")
    key = "expected_goal_involvements_per_90" if attack else "expected_goals_conceded_per_90"
    fx = [row["score"] for row in ticker._rows_for(ctx.team_name(el["team"]), proj or {},
                                                   market or {}, gw, 3)
          if row.get("opp") is not None]
    return {"form": analysis.f(el.get("form")),
            "chance_label": "xGI/90" if attack else "xGC/90",
            "chance": analysis.f(el.get(key)) if el.get(key) is not None else None,
            "fix": sum(fx) / len(fx) if fx else None}


# --- page -----------------------------------------------------------------

def source_notice(d):
    missing = [f"{name}: {row['detail']}" for name, row in d.get("source_health", {}).items()
               if not row["ok"]]
    if not missing:
        return ""
    return ('<p class="data-status data-warning" role="status">' + icon("doubtful")
            + '<span>Some data is unavailable. ' + e("; ".join(missing)) + '</span></p>')


def league_hero(d):
    """Where you stand in the mini-league: the place, and the two gaps that
    decide what next week can change - to the leader and to the next place.

    Your own season total is on the Squad tab only. During a live round the
    standings and picks endpoints refresh at different times (598 here, 600
    there on 2 Nov), so printing it in both places showed two totals; the
    gaps all come from the standings, so they stay consistent."""
    rows = d.get("standings") or []
    me = next((r for r in rows if r["mine"]), None)
    if not me:
        return ""
    leader = rows[0]
    above = next((r for r in reversed(rows) if r["rank"] < me["rank"]), None)
    below = next((r for r in rows if r["rank"] > me["rank"]), None)
    n = me["rank"]
    place = f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
    tiles = []
    if leader is not me:
        tiles.append(("To the top", leader["total"] - me["total"], f"behind {leader['name']}"))
    else:
        tiles.append(("Lead", me["total"] - (below["total"] if below else me["total"]),
                      f"ahead of {below['name']}" if below else "alone at the top"))
    if above and above is not leader:
        tiles.append(("Next place up", above["total"] - me["total"], f"behind {above['name']}"))
    if below:
        tiles.append(("Cushion", me["total"] - below["total"], f"ahead of {below['name']}"))
    tile_html = "".join(
        f'<div class="stat-tile"><span class="lab">{e(k)}</span><span class="big tnum">{v}</span>'
        f'<span class="stat-note">points {e(note)}</span></div>' for k, v, note in tiles[:2])
    return (f'<section class="league-top" aria-label="Your place in the league">'
            f'<div class="league-place"><span class="lab">{e(d["league_name"])}</span>'
            f'<span class="big tnum">{place}</span><span class="stat-note">of {len(rows)}</span>'
            f'{icon("mini-league", "league-cup")}</div>{tile_html}</section>')


CHIPS_UNAVAILABLE = (
    '<section class="card" id="chip-planner" tabindex="-1"><div class="card-head"><h2>Chip planner unavailable</h2>'
    '<span class="subvis">Needs fixture projections and selling prices; see the source status above.</span></div></section>')
# The parts of the page the transfer plan decides, and where each one sits.
PLAN_ROOTS = {"hero": ".hero", "pitch": ".squad-pitch", "plan": "#transfer-plan",
              "chips": "#chip-planner"}


def plan_parts(d):
    hero, pitch_card = squad_overview(d)
    return {"hero": hero, "pitch": pitch_card, "plan": d.get("plan", ""),
            "chips": d["chip_planner"] or CHIPS_UNAVAILABLE}


def keep_data(d, body, parts):
    """(script element, its HTML unescaped): each way of keeping players the
    plan would sell, as the parts of the page it changes. keep.js swaps them
    in. Portraits are most of a part's weight and nearly all are on the page
    already, so a part names those and carries only the new ones."""
    plan = d.get("plan_data")
    if not plan:
        return "", ""
    tail = 48

    def key(uri):
        return f"{len(uri)}-{uri[-tail:]}"

    on_page = {}
    for uri in set(re.findall(r'<img[^>]*?\ssrc="(data:[^"]+)"', body)):
        on_page.setdefault(key(uri), set()).add(uri)
    images = []

    def token(m):
        uri = m.group(1)
        if on_page.get(key(uri)) == {uri}:
            return f'src="~k{key(uri)}"'
        if uri not in images:
            images.append(uri)
        return f'src="~i{images.index(uri)}"'

    def sales(p):
        return [[m["out"], m["in"]] for w in p["weeks"] for m in w["moves"]]

    # Plans differ in few parts, so each distinct one is stored once.
    blocks = {}
    plans = {"": {"moves": sales(plan), "parts": {}}}
    for kept, changes in (d.get("keeps") or {}).items():
        new = {name: html for name, html in plan_parts({**d, **changes}).items()
               if html != parts[name]}
        plans["-".join(map(str, kept))] = {
            "moves": sales(changes["plan_data"]),
            "parts": {name: blocks.setdefault(html, len(blocks))
                      for name, html in new.items()}}
    data = {"squad": sorted(d["squad_ids"]), "roots": PLAN_ROOTS, "tail": tail,
            "plans": plans, "images": images,
            "html": [re.sub(r'src="(data:[^"]+)"', token, html) for html in blocks]}
    return (f'<script type="application/json" id="keep-data">{script_json(data)}</script>',
            "".join(blocks))


def squad_overview(d):
    """(the next-move hero, the starting XI card)."""
    ctx = d["ctx"]
    next_label = f"GW{d['next_gw']}" if d["next_gw"] <= 38 else "no upcoming gameweek"
    eh = d["entry_history"]

    week = d.get("week_projection") or {}
    projected = week.get("owned")
    preview_gain = week.get("gain")
    preview_hit = week.get("hit", 0)
    attention = d.get("attention") or []
    avg = d.get("gw_average")
    gw_pts = eh.get("points")

    def chip(move, text):
        if not move:
            return ""
        return (f'<span class="delta delta-{"up" if move > 0 else "down"}" '
                f'title="{"up" if move > 0 else "down"} {e(text)}">{e(text)}</span>')

    # Rank and league movement: positive means the rank number fell, a climb.
    rank_move = d.get("rank_move")
    rank_chip = chip(rank_move, compact_rank(rank_move) if rank_move else "")
    gap = ""
    if isinstance(gw_pts, (int, float)) and avg:
        diff = gw_pts - avg
        gap = (f'<span class="delta delta-{"up" if diff >= 0 else "down"}" '
               f'title="{abs(diff)} {"above" if diff >= 0 else "below"} average">{abs(diff)}</span>')
    projected_html = e(f"{projected:.1f}") if projected else "&ndash;"
    projected_note = "with C"
    if projected and week.get("transfers") is not None:
        projected_html = (f'<span data-lineup="owned">{projected:.1f}</span>'
                          f'<span data-lineup="transfers" hidden>{week["transfers"]:.1f}</span>')
        hit_words = f"after &minus;{preview_hit}" if preview_hit else "with transfers"
        projected_note = (f'<span data-lineup="owned">with C</span>'
                          f'<span data-lineup="transfers" hidden>{hit_words}</span>')
    bank_note = (f"sells {d['sell_value']:.1f}m" if d.get("sell_value")
                 else f"squad {eh.get('value', 0) / 10:.1f}m")
    rank_note = f"rank {d['overall_rank']:,}" if d.get("overall_rank") else ""

    action = d.get("next_action") or {}
    moves = action.get("moves", [])
    target = action.get("target")
    brief = d.get("brief_moves") or []

    def num(v, fmt="{:.1f}"):
        return "&ndash;" if v is None else fmt.format(v)

    def crest(opp):
        if not opp:
            return '<span class="mf-none">&ndash;</span>'
        where = "H" if opp["home"] else "A"
        if opp.get("crest"):
            return (f'<img src="{opp["crest"]}" alt="{e(opp["short"])} ({where})" '
                    f'title="{e(opp["name"])} ({where})">')
        return f'<span>{e(opp["short"])}</span>'

    # The headline is the decision itself: the players coming in, by name.
    # Without a transfer it is the action ("Roll 1 free transfer").
    if brief:
        headline = " <i>&amp;</i> ".join(e(m["in_name"]) for m in brief) + " in"
        kicker = f'{e(next_label)} &middot; {e(action.get("label", "The next move"))}'
    else:
        headline = e(action.get("label", "Advice unavailable"))
        kicker = f"{e(next_label)} &middot; The next move"
    if target:
        headline = f'<a data-dashboard-jump href="#{e(target)}">{headline}</a>'
    gain = action.get("projected_gain")
    gain_html = (f'<p class="hero-gain"><b class="tnum">+{gain:.1f}</b>'
                 f'<span>xP to GW{d["next_gw"] + action["horizon"] - 1}, after hits</span></p>'
                 if gain is not None else
                 f'<p class="hero-detail">{e(action.get("detail", "Supported projections are required."))}</p>')

    # One row per transfer: who goes, who comes, and the three figures that
    # decided it, the old value faded beside the new. No per-leg gain: the
    # legs of one move are evaluated together, so the one +xP sits above.
    labels = {m["figs"][1]["chance_label"] for m in brief}
    shared = labels.pop() if len(labels) == 1 else None
    rows = []
    for m in brief:
        out_figs, in_figs = m["figs"]
        tag = "" if shared else f'<small>{e(in_figs["chance_label"])}</small>'
        rows.append(
            f'<tr><th scope="row"><span class="was">{e(m["out_name"])}</span>{icon("next")}'
            f'<button type="button" class="player-link" data-player="{m["in_id"]}">{e(m["in_name"])}</button>'
            f'<small>{e(m["in_club"])} &middot; {m["in_price"]:.1f}m</small></th>'
            f'<td><span class="was">{crest(m.get("out_opp"))}</span>{crest(m.get("opp"))}</td>'
            f'<td><span class="was">{num(out_figs["form"])}</span><b>{num(in_figs["form"])}</b></td>'
            f'<td><span class="was">{num(out_figs["chance"], "{:.2f}")}</span>'
            f'<b>{num(in_figs["chance"], "{:.2f}")}</b>{tag}</td></tr>')
    table = (f'<table class="hero-moves tnum"><thead><tr><th scope="col">Out, in</th>'
             f'<th scope="col">Next</th><th scope="col">Form</th>'
             f'<th scope="col">{e(shared or "Chance")}</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table>' if rows else "")
    preview_note = d.get("transfer_preview_note", "Transfer preview unavailable.")
    caveat = "" if d.get("transfer_pick_pitch") else preview_note
    caveat_html = f'<p class="hero-caveat">{e(caveat)}</p>' if caveat else ""

    # The cast: the signings, large, standing on the scoreboard. With no
    # transfer to show, the captain takes the stage instead, ring behind him.
    captains = [(mode, c) for mode, c in ((m, (d.get("captains") or {}).get(m))
                                          for m in ("owned", "transfers")) if c]
    signings = [m for m in brief if m.get("in_photo")]
    cast = [f'<figure class="cast"><img class="cut" src="{m["in_photo"]}" {hook(m["in_id"], m["in_name"])}></figure>'
            for m in signings]
    if not cast:
        for mode, c in captains:
            if c.get("photo"):
                hidden = " hidden" if mode == "transfers" else ""
                cast.append(
                    f'<figure class="cast cast-cap" data-lineup="{mode}"{hidden}>'
                    f'<svg class="ring" aria-hidden="true" viewBox="0 0 200 200"><circle cx="100" cy="100" r="86"/></svg>'
                    f'<img class="cut" src="{c["photo"]}" {hook(c["id"], c["name"])}></figure>')
    cast_html = f'<div class="hero-cast" data-count="{len(signings) or 1}">{"".join(cast)}</div>' if cast else ""

    # A week without a transfer: the captain is the week's decision, so he is
    # named in the copy beside his figure and leaves the board (one home).
    cap_block = ""
    if not signings:
        for mode, c in captains:
            hidden = " hidden" if mode == "transfers" else ""
            opp = c.get("opp")
            where = (f'{crest(opp)}<span>v {e(opp["name"])}, {"home" if opp["home"] else "away"}</span>'
                     if opp else "<span>no fixture</span>")
            xp = f'{c["xp"]:.1f}' if c.get("xp") is not None else "&ndash;"
            cap_block += (f'<div class="hero-cap" data-lineup="{mode}"{hidden}>'
                          f'<span class="lab">{icon("captain")} Captain</span>'
                          f'<button type="button" class="player-link disp" data-player="{c["id"]}">{e(c["name"])}</button>'
                          f'<span class="hero-cap-opp">{where}</span>'
                          f'<span class="hero-cap-xp"><b class="tnum">{xp}</b><small>xP</small></span></div>')

    def cell(big, unit, note):
        return (f'<dd class="board-big"><b class="tnum">{big}</b><small>{unit}</small></dd>'
                f'<dd class="board-note">{note}</dd>')

    # The captain's cell carries a face, so the board says who as well as how many.
    cap_cells = ""
    for mode, c in captains:
        attrs = f' data-lineup="{mode}"' + (" hidden" if mode == "transfers" else "")
        face = (f'<img class="face board-face" src="{c["photo"]}" {hook(c["id"], c["name"])}>'
                if c.get("photo") else "")
        opp = c.get("opp")
        where = f'v {e(opp["short"])} ({"H" if opp["home"] else "A"})' if opp else "no fixture"
        xp = f'{c["xp"]:.1f}' if c.get("xp") is not None else "&ndash;"
        cap_cells += (f'<dd class="board-big"{attrs}>{face}<b class="tnum">{xp}</b><small>xP</small></dd>'
                      f'<dd class="board-note"{attrs}><button type="button" class="player-link" '
                      f'data-player="{c["id"]}">{e(c["name"])}</button> {where}</dd>')

    if attention:
        news_big = len(attention)
        news_note = "".join(f"<span><b>{e(nm)}</b> {e(why)}</span>" for nm, why in attention[:2])
    else:
        news_big, news_note = 0, "in the eleven"
    gw_note = (f"avg {avg} " if avg else "") + gap
    if d.get("verdict"):
        gw_note += f'<span>{d["verdict"]}</span>'
    board = [
        (f"GW{d['gw']}", cell(e(gw_pts if gw_pts is not None else "–"), "pts", gw_note)),
        ("Season", cell(e(eh.get("total_points", "–")), "pts", f"{rank_note} {rank_chip}")),
        (f"{e(next_label)} projected", cell(projected_html, "xP", projected_note)),
    ]
    if cap_cells and not cap_block:
        board.append((f'{icon("captain")} Captain', cap_cells))
    board += [
        ("Bank", cell(f"{eh.get('bank', 0) / 10:.1f}", "m", e(bank_note))),
        ("Team news", cell(news_big, "flagged", news_note)),
    ]
    board_html = "".join(f'<div><dt class="lab">{lab}</dt>{body}</div>' for lab, body in board)

    top10k_link = '<a data-dashboard-jump href="#top10k">Top 10k</a>' if d.get("elite") else ""
    hero_html = f'''<section class="hero" aria-labelledby="decision-title">
      <div class="hero-bg" aria-hidden="true"><i></i><i></i><i></i></div>
      <div class="hero-copy">
        <span class="lab" id="decision-title">{kicker}</span>
        <h2 class="hero-title disp">{headline}</h2>
        <div class="hero-act">{gain_html}
          <div class="hero-links"><a data-dashboard-jump href="#transfer-plan">The full plan</a>
            <a data-dashboard-jump href="#chip-planner">Chips</a>{top10k_link}</div></div>
        {table}{cap_block}{caveat_html}
      </div>
      {cast_html}
      <dl class="hero-board">{board_html}</dl>
    </section>'''

    weekly_gain = ""
    if preview_gain is not None:
        gain_text = f"{preview_gain:+.1f}".replace("-", "−")
        weekly_gain = (f'<span class="preview-gain {"gain-negative" if preview_gain < 0 else "gain-positive"}">'
                       f'{e(next_label)} {gain_text} xP{" after hit" if preview_hit else ""}</span>')

    pitch_html = f"""<section class="card squad-pitch">
      <div class="team-sheet-head"><div class="card-head"><h2>Starting XI{components.info_btn()}</h2>
        <span class="sub" hidden>xP weighs recent minutes, predicted line-ups, underlying numbers and the fixture. The same model scores every player on the page.</span>
      </div>
      <div class="pkview tabbar" role="tablist" aria-label="Pitch view">
        <button class="pkbtn" role="tab" aria-selected="true" data-view="pk">Next gameweek</button>
        <button class="pkbtn" role="tab" aria-selected="false" data-view="ov">Season</button>
        <button class="pkbtn" role="tab" aria-selected="false" data-view="gw">Last gameweek</button>
      </div>
      </div>
      <div class="pitch-controls">
        <button type="button" data-pkview="pk" class="lineup-toggle" role="switch" aria-checked="false" {'disabled' if not d.get('transfer_pick_pitch') else ''}><span class="lineup-switch" aria-hidden="true"><span class="lineup-thumb"></span></span><span class="toggle-label"><span>Preview transfers</span>{weekly_gain}</span></button>
        <div class="statsel" role="group" aria-label="Figure shown on the pitch" hidden>
          <button class="stbtn" data-stat="p" aria-pressed="true">points</button>
          <button class="stbtn" data-stat="g" aria-pressed="false">per game</button>
          <button class="stbtn" data-stat="x" aria-pressed="false">xGI</button>
        </div>
        <button class="epbtn" aria-label="Projected points breakdown" aria-pressed="false"{'' if 'epside' in d['pick_pitch'] else ' hidden'}>Breakdown</button>
      </div>
      <div class="pitch-context" aria-live="polite">
        <div data-pkview="pk">
          <div class="lineup-summaries">
            <p data-lineup="owned">{e(d.get('owned_lineup_note', 'Suggested XI unavailable: supported projections are required.'))}</p>
            <p data-lineup="transfers" hidden>{e(d.get('transfer_lineup_note', 'Transfer preview unavailable.'))}</p>
          </div>
        </div>
      </div>
      <div class="pitch-panels">
        <div class="pkpanel" data-view="ov" hidden>{d['pitch']}</div>
        <div class="pkpanel" data-view="pk"><div class="lineup-variants">
          <div data-lineup="owned">{d['pick_pitch']}</div>
          <div data-lineup="transfers" hidden>{d.get('transfer_pick_pitch', '')}</div>
        </div></div>
      </div>
    </section>"""
    return hero_html, pitch_html


def render(d, standalone=True):
    title = d["team_name"]
    parts = plan_parts(d)
    tab_buttons = "".join(
        f'<button class="tab" role="tab" aria-selected="{"true" if n == 0 else "false"}" '
        f'data-panel="{panel}">{icon(ico)}<span>{label}</span></button>'
        for n, (panel, ico, label) in enumerate((
            ("p-squad", "squad", "Squad"), ("p-market", "planning", "Planning"),
            ("p-league", "mini-league", "League"), ("p-scout", "scout", "Scout"))))
    body = f"""
<nav class="side" aria-label="Dashboard">
  <span class="brand"><span class="brand-mark">{LOGO_SVG}</span>FPL<br>Insights</span>
  <div class="tabs" role="tablist" aria-label="Dashboard sections" aria-orientation="vertical">{tab_buttons}</div>
  <span class="side-gw">GW<b class="tnum">{d['gw']}</b></span>
</nav>
<div class="main">
<header class="topbar"><div class="topbar-in">
  <span class="wordmark">{LOGO_SVG}FPL Insights</span>
  <div class="railwrap" hidden><nav class="rail" aria-label="Sections on this tab"></nav></div>
  <span class="stamp" role="status" data-generated="{e(d.get('generated_iso', ''))}">Gameweek {d['gw']} &middot; <span class="data-age">{e(d['generated'])}</span></span>
</div></header>

<div class="wrap">
  <section class="product-intro" aria-labelledby="product-purpose">
    <div>
      <span class="lab">{e(d['manager'])}’s Fantasy Premier League squad</span>
      <h1 id="product-purpose" class="disp">{e(title)}</h1>
    </div>
    <div class="intro-links">
      <a href="https://github.com/JonnoMillar/fpl-insights">Source code <span aria-hidden="true">↗</span></a>
      <details class="about-methods">
        <summary>About &amp; methods</summary>
        <div class="about-copy">
          <p>Built by Jonno Millar to turn the numbers behind the points into captain, transfer and chip decisions. Explore the published squad, compare mini-league results, or use Scout to find and compare players.</p>
          <p>Player statistics come from the public Fantasy Premier League API, including Opta's expected goals and expected assists. Their sum, expected goal involvement (xGI), describes the quality of chances a player takes and creates. Fixtures, market odds and predicted line-ups inform the analysis.</p>
          <p>Projections are estimates. Snapshots refresh on a best-effort schedule. Advice uses your last published squad and bank, not changes made since. Double gameweeks are not planned.</p>
          <a href="https://github.com/JonnoMillar/fpl-insights#how-it-works">Read about the data and approach <span aria-hidden="true">↗</span></a>
        </div>
      </details>
    </div>
  </section>

{source_notice(d)}
  <div class="panel" id="p-squad" role="tabpanel">
    <div class="squad-overview">
    {parts['hero']}
    {parts['pitch']}
    </div>
    {d['captaincy']}
    {d['findings']}
    <details class="card collapsible">
      <summary class="card-head"><h2>Your 15</h2></summary>
      {d['squad_table']}
    </details>
  </div>

  <div class="panel" id="p-market" role="tabpanel" hidden>
    {d.get('plan_kits', '')}{parts['plan']}
    {d.get('deck', '')}
    {parts['chips']}
    {d['fixture_runs']}
    {d['ticker']}
    {d['price_watch']}
  </div>

  <div class="panel" id="p-league" role="tabpanel" hidden>
    {league_hero(d)}
    <section class="card">
      <div class="card-head"><h2>{e(d['league_name'])}{components.info_btn()}</h2>
        <span class="sub" hidden>XI xGI: each starter's expected goal involvement per 90, summed.</span>
      </div>
      {d['league_table']}
    </section>
    {d['position_chart']}
    {d.get('season', '')}
    <div class="own-row">{d['template']}<div class="own-side">{d['differentials']}</div></div>
    {d['rivals']}
    {d['watchlist']}
    <section class="card">
      <div class="card-head"><h2>Chips used</h2></div>
      {d['chips']}
    </section>
  </div>

  <div class="panel" id="p-scout" role="tabpanel" hidden>
    {d['scout'] or d['elite']}
  </div>


  <dialog class="pf" aria-labelledby="pf-name">
    <button class="pf-close" type="button" aria-label="Close player profile">{icon("close")}</button>
    <div class="pf-body"></div></dialog>
  <p class="foot"><a href="https://github.com/JonnoMillar/fpl-insights">source and
  phone alerts</a></p>
</div>
</div>
"""
    # Every face opens one profile; its data covers exactly the players the
    # page shows, and the build stops if a face would open nothing.
    keep_island, keep_html = keep_data(d, body, parts)
    body += playerprofile.island(body + keep_html, d.get("profiles")) + keep_island
    # Noto Sans is requested as a weight range: the CSS uses 400 to 900, and a
    # narrower request would silently synthesise the heavy weights.
    fonts = (
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
        "family=Noto+Sans:wght@400..900&display=swap\">"
    )
    head = f"<title>FPL Insights · {e(title)}</title>{FAVICON}{SOCIAL_META}{fonts}<style>{CSS}{ICON_CSS}</style>"
    page = (
        f"{head}{body}<script>{KEEP_JS}</script><script>{JS}</script>"
        f"<script>{PROFILE_JS}</script><script>{CAPTAINCY_JS}</script>"
        f"<script>{LEAGUECHART_JS}</script><script>{TICKER_JS}</script>"
        f"<script>{SCOUT_JS}</script><script>{PLANVIEW_JS}</script>"
    )
    if not standalone:
        return page
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"{head}</head><body>{body}<script>{KEEP_JS}</script><script>{JS}</script>"
        f"<script>{PROFILE_JS}</script>"
        f"<script>{CAPTAINCY_JS}</script>"
        f"<script>{LEAGUECHART_JS}</script>"
        f"<script>{TICKER_JS}</script>"
        f"<script>{SCOUT_JS}</script>"
        f"<script>{PLANVIEW_JS}</script></body></html>"
    )


PRICE_HISTORY_PATH = Path(__file__).with_name("price_history.json")
PRICE_HISTORY_DAYS = 8


def _update_price_history(ctx):
    """Record today's prices and return each player's change over the window.

    FPL's API only ever gives the change since the season started
    (cost_change_start) or since today's single recalculation
    (cost_change_event) - there is no "this week" field to read, so the
    Price movement card needs its own memory of what prices were a few days
    ago. One snapshot per calendar day, trimmed to the last
    PRICE_HISTORY_DAYS and committed to the repo alongside the built
    artifact (see build.yml), the same way the artifact itself persists
    between runs. Until this has run daily for about a week, the oldest
    snapshot for a newly-tracked player is today's, so the reported change
    is 0 - a real gap, not a bug, that closes itself within a week of
    shipping this.
    """
    today = datetime.now(timezone.utc).date().isoformat()
    try:
        hist = json.loads(PRICE_HISTORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hist = {}
    for pid, el in ctx.players.items():
        key = str(pid)
        entries = hist.get(key) or []
        if entries and entries[-1][0] == today:
            entries[-1][1] = el["now_cost"]
        else:
            entries.append([today, el["now_cost"]])
        hist[key] = entries[-PRICE_HISTORY_DAYS:]
    try:
        PRICE_HISTORY_PATH.write_text(json.dumps(hist, separators=(",", ":")),
                                       encoding="utf-8")
    except OSError as ex:
        print(f"[price history] could not save: {ex}")
    weekly = {}
    for pid, el in ctx.players.items():
        entries = hist.get(str(pid)) or []
        baseline = entries[0][1] if entries else el["now_cost"]
        weekly[pid] = (el["now_cost"] - baseline) / 10.0
    return weekly


def projections_export(ctx, proj, gw, market, baselines, eps_by_id):
    """Next gameweek's expected points for every player, as plain JSON.

    Published next to the page (projections.json) so the phone-alert bot in
    the separate fpl-lineup-alert repo can rank substitutions and captain
    picks on this model instead of points per game. Fetching the deployed
    file keeps each repo free of the other's code.

    The owned squad reuses the numbers the pitch shows (eps_by_id); everyone
    else gets the same scorer here. One gameweek only: "who should start this
    week" is the question, and case_score's windowed total is not it.
    """
    priors = transfers.positional_priors(ctx)
    out = {}
    for el in ctx.players.values():
        s = eps_by_id.get(el["id"]) or transfers.candidate_score(
            el, ctx, proj, gw, market, baselines, priors)
        if s:
            out[str(el["id"])] = round(s["total"], 2)
    return {
        "gw": gw,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "xp": out,
    }


def build(entry_id, league_id, ttl=fplapi.DEFAULT_TTL, gw=None, limit=25,
          elite_depth=elite.SAMPLE_SIZE):
    """Gather everything the page needs."""
    ctx = analysis.Ctx.load(ttl=ttl)
    gw = gw or ctx.last_event_with_picks()
    # Still recorded every build (CI commits the file), though no card reads
    # the weekly change since the Price movement card was cut.
    _update_price_history(ctx)

    picks = analysis.squad_for(entry_id, gw, ctx)
    meta = fplapi.entry(entry_id, ttl=ttl)
    cap = next((p["element"] for p in picks["picks"] if p["is_captain"]), None)
    vice = next((p["element"] for p in picks["picks"] if p["is_vice_captain"]), None)

    xi_ids = [p["element"] for p in picks["picks"] if p["position"] <= 11]
    bench_ids = [p["element"] for p in picks["picks"] if p["position"] > 11]
    reports = {pid: analysis.build_player(ctx, pid, ttl=ttl)
               for pid in xi_ids + bench_ids}
    xi = [reports[i] for i in xi_ids]
    bench = [reports[i] for i in bench_ids]

    try:
        matched = pulse.attach(ctx, ttl=ttl)
    except fplapi.FplError as ex:
        fplapi.note("Opta stats", False, str(ex)[:120])
        matched = 0
    if matched:
        print(f"[pulse] {matched} players matched to Premier League Opta stats")

    shirts = {}
    for tid, t in ctx.teams.items():
        for keeper in (False, True):
            uri = fplapi.shirt_data_uri(t["code"], keeper=keeper)
            if uri:
                shirts[(tid, keeper)] = uri

    photos = {}
    for r in xi + bench:
        uri = fplapi.photo_data_uri(r.element)
        if uri:
            photos[r.element["id"]] = uri

    badges, big_badges, profile_badges = {}, {}, {}
    for tid, t in ctx.teams.items():
        uri = fplapi.badge_data_uri(t["code"])
        if uri:
            badges[tid] = uri
            big_badges[tid] = fplapi.badge_data_uri(t["code"], size=200)
            # The profile ships each crest once and draws it at 40px at most.
            profile_badges[tid] = fplapi.badge_data_uri(t["code"], size=64)

    rows, squads, by_name, histories = [], {}, {}, {}
    league_name = "Mini-league"
    if league_id:
        data = fplapi.league_standings(league_id, ttl=ttl)
        league_name = data["league"]["name"]
        rows = data["standings"]["results"][:limit]
        for r in rows:
            try:
                p = analysis.squad_for(r["entry"], gw, ctx)
            except fplapi.FplError:
                continue
            squads[r["entry"]] = p
            by_name[r["entry_name"]] = p
            try:
                histories[r["entry_name"]] = fplapi.entry_history(r["entry"], ttl=ttl)
            except fplapi.FplError:
                pass

    squad_ids = xi_ids + bench_ids
    pw = analysis.price_watch(ctx, squad_ids)

    proj = ffs.projections(ttl=ttl)
    try:
        odds.build_club_lookup(ctx)
        market = odds.by_club(ctx, ttl=ttl)
    except fplapi.FplError as ex:
        print(f"[odds] skipped: {ex}")
        market = {}
    next_gw = ctx.next_event() or 39  # 39 is an ended season, never a scored fixture
    if next_gw == 39:
        proj, market = {}, {}
    doubles = {}
    for fx in ctx.fixtures:
        if next_gw <= (fx.get("event") or 0) < min(39, next_gw + 8):
            for tid in (fx["team_h"], fx["team_a"]):
                key = (tid, fx["event"])
                doubles[key] = doubles.get(key, 0) + 1
    incomplete = False
    for (tid, event), count in doubles.items():
        if count != 1:
            continue
        fx = next(fx for fx in ctx.fixtures if fx.get("event") == event
                  and tid in (fx["team_h"], fx["team_a"]))
        home = tid == fx["team_h"]
        key = (ctx.team_name(tid), event)
        row = proj.get(key)
        opp = ctx.team_name(fx["team_a"] if home else fx["team_h"])
        if not row or row.get("opp") != opp or (row.get("ven", "H").upper() == "H") != home:
            incomplete = True
            proj.pop(key, None)
    advice_supported = bool(proj) and not incomplete and not any(n > 1 for n in doubles.values())
    fplapi.note("recommendations", advice_supported,
                "single-fixture window" if advice_supported else
                "No upcoming gameweek" if next_gw == 39 else
                "Fixture coverage incomplete; advice withheld" if incomplete and proj else
                "Double gameweeks are not modelled; advice withheld" if proj else
                "Fixture projections unavailable; advice withheld")
    baselines = analysis.team_attack_baselines(ctx)
    # One event_live call per gameweek so far, shared across every position -
    # see scout.season_live. It also feeds every projection on the page: the
    # scorer reads who has been playing from ctx.match_log, so this comes
    # before anything is scored. Fails soft like the other optional sections
    # (odds, elite): without it the scorer falls back to season totals.
    scout_priors = transfers.priors_for(ctx)
    try:
        scout_live = scout.season_live(ctx, ctx.current_event() or 1, ttl=ttl)
        ctx.match_log = playing_time.match_log(
            ctx, scout_live, playing_time.record_absences(ctx))
        if any(m.get("multipleFixtures") for matches in scout_live.values() for m in matches):
            fplapi.note("Scout defensive hit rates", False,
                        "Double-fixture weeks excluded; season totals still include them")
        scout_pools = {
            pos: scout.pool(ctx, pos, scout_live, proj, next_gw=next_gw,
                            market=market, baselines=baselines, priors=scout_priors)
            for pos in scout.POSITIONS
        }
        scout_fixtures = scout.club_fixture_runs(ctx, proj, next_gw)
    except fplapi.FplError as ex:
        print(f"[scout] skipped: {ex}")
        scout_live, scout_pools, scout_fixtures = {}, {}, []
    eps = []
    for r in xi + bench:
        ep = analysis.expected_points(r, ctx, proj, next_gw,
                                      market=market, baselines=baselines)
        if ep:
            eps.append((r, ep))
    eps_by_id = {r.element["id"]: ep for r, ep in eps}
    blank_ids = {r.element["id"] for r in xi + bench if not any(
        fx.get("event") == next_gw and r.element["team"] in (fx["team_h"], fx["team_a"])
        for fx in ctx.fixtures)}
    owned_lineup = next_squad.select(xi + bench, eps_by_id, blank_ids) if advice_supported else None
    cap_matrix = captaincy.matrix(ctx, owned_lineup["xi"], eps_by_id) if owned_lineup else None

    elite_res = None
    if elite_depth:
        try:
            found = elite.update(ctx, size=elite_depth, ttl=ttl)
            elite_res = elite.compare(ctx, squad_ids, found)
            fplapi.note("top 10k", True,
                        f"GW{found['gw']}, {found['n']} squads" if found else
                        "waiting for a finished gameweek")
        except (fplapi.FplError, KeyError, ValueError, OSError) as ex:
            # Keep showing the last saved counts when a refresh fails.
            saved = elite.load(elite.STATE_PATH).get("result")
            elite_res = elite.compare(ctx, squad_ids, saved)
            fplapi.note("top 10k", False, str(ex)[:120])

    # Optional: a missing source drops the season chapter, never the page.
    season_review = None
    try:
        season_review = season.review(entry_id, ctx, ttl=ttl)
        fplapi.note("season review", True,
                    "" if season_review else "no finished gameweek yet")
    except (fplapi.FplError, KeyError, ValueError) as ex:
        fplapi.note("season review", False, str(ex)[:120])

    # --- the week's verdict ------------------------------------------------
    ev_now = next((x for x in ctx.events if x["id"] == gw), None)
    gw_average = (ev_now or {}).get("average_entry_score") or None
    rank_move = None
    try:
        hist = fplapi.entry_history(entry_id, ttl=ttl).get("current", [])
        by_ev = {h["event"]: h for h in hist}
        now_r = (by_ev.get(gw) or {}).get("overall_rank")
        prev_r = (by_ev.get(gw - 1) or {}).get("overall_rank")
        if now_r and prev_r:
            rank_move = prev_r - now_r   # positive is a climb
    except fplapi.FplError as ex:
        print(f"[hero] rank movement unavailable: {ex}")

    # Anyone in the XI whose club has not played this gameweek yet. Drives
    # whether the verdict looks forward or back.
    pending = []
    for r in xi:
        fx = [x for x in ctx.fixtures
              if x.get("event") == gw and r.element["team"] in (x["team_h"], x["team_a"])]
        if fx and not ctx._is_played(fx[0]):
            pending.append(r.name)
    verdict = week_verdict(
        ctx, gw, set(xi_ids + bench_ids), cap,
        picks.get("entry_history", {}).get("points"), gw_average, pending,
    )

    bank = (picks.get("entry_history", {}).get("bank") or 0) / 10.0
    total_sell, sell_values = None, None
    try:
        total_sell, sell_values = analysis.squad_sell_value(entry_id, ctx, xi + bench, ttl=ttl)
        fplapi.note("selling prices", True, "purchase history recovered")
    except fplapi.FplError as ex:
        fplapi.note("selling prices", False, str(ex)[:120])
        print(f"[transfers] unavailable: {ex}")
    moves_available = advice_supported and sell_values is not None
    free_ts = analysis.free_transfers(entry_id, next_gw, ttl=ttl)
    pair_hit = analysis.transfer_cost(2, free_ts)
    print(f"[transfers] {free_ts if free_ts is not None else '?'} free, "
          f"a pair costs {pair_hit}")
    swaps = transfers.suggest(
        ctx, xi + bench, proj, next_gw, market, baselines,
        bank=bank, limit=6, elite=elite_res, sell_values=sell_values,
    ) if moves_available else []
    for sw in swaps:
        el = sw["in"]
        sw["in_club"] = ctx.team_name(el["team"])
        sw["out_photo"] = photos.get(sw["out"].element["id"])
        sw["in_photo"] = fplapi.photo_data_uri(el, big=True)
        sw["out_shirt"] = shirts.get(
            (sw["out"].element["team"], sw["out"].pos == "GKP"))
        sw["in_shirt"] = shirts.get((el["team"], ctx.pos(el) == "GKP"))
        sw["opp"] = next_opponent(ctx, el["team"], next_gw, badges)
        sw["figs"] = (player_figures(ctx, sw["out"].element, next_gw, proj, market),
                      player_figures(ctx, el, next_gw, proj, market))

    pairings = transfers.pair_suggestions(
        ctx, xi + bench, proj, next_gw, market, baselines,
        bank=bank, limit=None, elite=elite_res, hit_cost=pair_hit, sell_values=sell_values,
    ) if moves_available else []
    my_row = next((r for r in rows if r["entry"] == entry_id), None)
    my_name = my_row["entry_name"] if my_row else None
    my_xgi = analysis.squad_underlying(picks, ctx)["xgi"]
    ranked = sorted(
        ((analysis.squad_underlying(p, ctx)["xgi"], n) for n, p in by_name.items()),
        reverse=True,
    )
    xgi_note = "expected involvement of your XI"
    if ranked and my_name:
        place = next((i for i, (_v, n) in enumerate(ranked, 1) if n == my_name), None)
        if place:
            xgi_note = f"{place} of {len(ranked)} in the league"

    own = analysis.league_ownership(by_name) if by_name else {}
    tpl = template_xi(own, by_name, ctx) if own else None
    top10k_photos = {}
    for block, picked in (cards_top10k.picks(elite_res) if elite_res else {}).items():
        for r in picked:
            if r["id"] not in top10k_photos:
                top10k_photos[r["id"]] = fplapi.photo_data_uri(
                    ctx.players[r["id"]], big=block in ("stars", "captain"))
    league_photos = dict(photos)
    if own and my_name:
        for pid, _owners in your_differentials(own, ctx, my_name):
            league_photos.setdefault(pid, fplapi.photo_data_uri(
                ctx.players[pid]))
    # The handful of rival-owned scorers the card below actually shows, so
    # this is a few extra portrait requests rather than one per player in
    # the league.
    rivals_rows = rival_returns(own, by_name, ctx, my_name, set(squad_ids))
    RIVALS_WINDOW_WEEKS = 3
    rivals_window_rows = rival_returns_window(
        rows, ctx, my_name, set(squad_ids), gw,
        weeks=RIVALS_WINDOW_WEEKS, ttl=ttl)
    for row in rivals_rows + rivals_window_rows:
        league_photos.setdefault(row["id"], fplapi.photo_data_uri(
            ctx.players[row["id"]]))

    watchlist_rows = []
    if own and proj:
        watchlist_rows = differential_watchlist(
            own, ctx, proj, market, baselines, next_gw, squad_ids)
        for row in watchlist_rows:
            league_photos.setdefault(row["id"], fplapi.photo_data_uri(
                ctx.players[row["id"]]))

    # Same graceful-degradation shape ticker.fixture_ticker already uses
    # for the same reason: if proj never arrived this build, there is
    # nothing honest to recommend, so the whole card skips rather than
    # showing a set of zeroed or misleading cards.
    fh = tc = bb = wc = None
    used = {}
    chips_verified = False
    if advice_supported and total_sell is not None:
        bank_m = bank
        fh = chips.free_hit(ctx, xi, proj, market, baselines, next_gw,
                            budget=total_sell + bank_m)
        tc = chips.triple_captain(ctx, xi, proj, market, baselines, next_gw)
        bb = chips.bench_boost(ctx, bench, proj, market, baselines, next_gw,
                               bank=bank_m, full_squad=xi + bench, sell_values=sell_values)
        wc = chips.wildcard(ctx, xi + bench, proj, market, baselines, next_gw,
                            budget=total_sell + bank_m)
        try:
            used = chips.used_chips_this_half(entry_id, next_gw, ttl=ttl)
            chips_verified = True
        except fplapi.FplError as ex:
            print(f"[chips] chip history unavailable: {ex}")

    # One scoring pass over the whole league, shared by the knee-jerk card
    # and the Buy/Sell/Keep/Avoid board so the two cannot disagree with
    # each other about the same player.
    # `always` is your own fifteen: eligibility decides who is worth signing,
    # not who you already own, and dropping a flagged player from this dict
    # leaves the board holding fourteen - which is not a squad best_xi can
    # field, so every XI-based comparison it makes silently returned zero.
    lg_scores = transfers.league_scores(
        ctx, proj, next_gw, market, baselines,
        always={r.element["id"] for r in xi + bench})
    kj = transfers.kneejerk(ctx, xi + bench, lg_scores, bank=bank, sell_values=sell_values) if moves_available else None
    # The knee-jerk pick has no card of its own: it rides on the deck, as a
    # tagged card. "Suggested pairs" runs its own top-gain search and has no
    # reason to have found the pairing that reaches him - he is a one-week
    # impulse buy, not necessarily one of the best multi-week upgrades - so
    # it is built here, once funder_pair has done the sell/buy legwork.
    fp = kj.get("funder_pair") if kj else None
    if fp and kj.get("ep") is not None:
        target_el = ctx.players[kj["id"]]
        repl_el = fp["replacement"]
        primary, second = fp["primary"], fp["second"]
        already_shown = any(
            {primary.element["id"], second.element["id"]}
            == {leg["out"].element["id"] for leg in p["legs"]}
            and target_el["id"] in {leg["in"]["id"] for leg in p["legs"]}
            for p in pairings
        )
        if not already_shown:
            primary_gain = kj["ep"] - lg_scores.get(
                primary.element["id"], {}).get("total", 0.0)
            second_gain = fp["replacement_score"]["total"] - lg_scores.get(
                second.element["id"], {}).get("total", 0.0)
            spend = (
                (target_el["now_cost"] + repl_el["now_cost"]) / 10.0
                - sell_values[primary.element["id"]] - sell_values[second.element["id"]]
            )
            own_pool = [transfers._own_pool_row(r, lg_scores[r.element["id"]]["total"])
                        for r in xi + bench if r.element["id"] in lg_scores]
            base_value = transfers._xi_value(own_pool)
            after_pool = [p for p in own_pool if p["id"] not in
                          (primary.element["id"], second.element["id"])]
            after_pool += [transfers._candidate_pool_row(target_el, ctx, kj["ep"]),
                           transfers._candidate_pool_row(repl_el, ctx, fp["replacement_score"]["total"])]
            after_value = transfers._xi_value(after_pool)
            combined_gain = ((after_value - base_value) if after_value is not None and base_value is not None
                             else primary_gain + second_gain)
            combined_gain += transfers.BENCH_AUTOSUB_ALLOWANCE * (primary_gain + second_gain)
            pairings.append({
                "tag": f"Reaches the knee-jerk pick, {target_el['web_name']}",
                "legs": [
                    {"out": primary, "in": target_el, "gain": primary_gain,
                     "out_photo": photos.get(primary.element["id"]),
                     "in_photo": fplapi.photo_data_uri(target_el, big=True),
                     "out_shirt": shirts.get(
                         (primary.element["team"], primary.pos == "GKP")),
                     "in_shirt": shirts.get(
                         (target_el["team"], ctx.pos(target_el) == "GKP"))},
                    {"out": second, "in": repl_el, "gain": second_gain,
                     "out_photo": photos.get(second.element["id"]),
                     "in_photo": fplapi.photo_data_uri(repl_el, big=True),
                     "out_shirt": shirts.get(
                         (second.element["team"], second.pos == "GKP")),
                     "in_shirt": shirts.get(
                         (repl_el["team"], ctx.pos(repl_el) == "GKP"))},
                ],
                "gain": combined_gain,
                "after_hit": combined_gain - pair_hit,
                "bank_after": bank - spend,
            })
    # The transfer plan: which moves in which week, holding the squad's cheap
    # slots, with Bench Boost/Triple Captain timed inside it. The hero action
    # reads its first week, and the single/pair lists below are tagged with
    # when each move is best made, so the page gives one answer, not three.
    plan = None
    if moves_available:
        cap_first = None
        if cap_matrix:
            top = cap_matrix["candidates"][0]
            cap_first = next((r.element["id"] for r in owned_lineup["xi"]
                              if r.name == top["player"] and r.team == top["team"]), None)
        plan = planner.build(ctx, xi + bench, proj, market, baselines, next_gw, bank,
                             sell_values, free_ts, used if chips_verified else None,
                             captain_first=cap_first,
                             compare={**planner.deck_squads((r.element["id"] for r in xi + bench),
                                                            swaps, pairings),
                                      **({"wildcard": {p["id"] for p in wc["ideal_xi"] + wc["ideal_bench"]}}
                                         if wc and wc.get("ideal_xi") else {})})
        if plan:
            swaps, pairings = planner.reprice_deck(plan, swaps, pairings, pair_hit or 0, bank)
        else:
            pairings = transfers.distinct_pairs(pairings, 4)
        for pr in (p for p in pairings if not p.get("tag")):
            for leg in pr["legs"]:
                el = leg["in"]
                leg["out_photo"] = photos.get(leg["out"].element["id"])
                leg["in_photo"] = fplapi.photo_data_uri(el, big=True)
                leg["out_shirt"] = shirts.get(
                    (leg["out"].element["team"], leg["out"].pos == "GKP"))
                leg["in_shirt"] = shirts.get((el["team"], ctx.pos(el) == "GKP"))
                leg["figs"] = (player_figures(ctx, leg["out"].element, next_gw, proj, market),
                               player_figures(ctx, el, next_gw, proj, market))
        # Portraits for the plan's move cards: the owned side is already
        # loaded, the signings are a few requests, once each.
        for week in (w for p in ([plan, *plan["keeps"].values()] if plan else ()) for w in p["weeks"]):
            for move in week["moves"]:
                for pid in (move["out"], move["in"]):
                    if pid not in photos:
                        photos[pid] = fplapi.photo_data_uri(ctx.players[pid])
    def plan_sections(plan, keepable, report=False):
        """Everything on the page that follows from a plan. Built for the
        plan itself, then for each plan that keeps a player it would sell."""
        action = next_action.choose(plan, free_ts, moves_available, next_gw,
            (("freehit", "Free Hit", fh),), used if chips_verified else None)
        # The brief and preview repeat the plan's first-week moves.
        action["moves"] = [{"out": reports[move["out"]], "in": ctx.players[move["in"]]}
                           for move in action.get("moves", [])]
        chip_name = {"freehit": "Free Hit", "3xc": "Triple Captain", "bboost": "Bench Boost"}.get(action.get("chip"))
        chip_note = chip_name or ""
        if action.get("chip") == "freehit":
            chip_note += " — replacement squad is in the chip planner"
        preview_reports, preview_eps, transfer_lineup = [], {}, None
        preview_blanks = set()
        moves = action.get("moves", [])
        preview_note = "No suggested transfers to preview."
        if owned_lineup and moves:
            try:
                preview_reports = [analysis.build_player(ctx, move["in"]["id"], ttl=ttl) for move in moves]
                changed = next_squad.apply_transfers(xi + bench, preview_reports, moves, bank, sell_values)
                if changed:
                    preview_eps = dict(eps_by_id)
                    for r in preview_reports:
                        photos[r.element["id"]] = fplapi.photo_data_uri(r.element)
                        ep = analysis.expected_points(r, ctx, proj, next_gw, market=market, baselines=baselines)
                        if ep:
                            preview_eps[r.element["id"]] = ep
                    preview_blanks = {r.element["id"] for r in changed if not any(
                        fx.get("event") == next_gw and r.element["team"] in (fx["team_h"], fx["team_a"])
                        for fx in ctx.fixtures)}
                    transfer_lineup = next_squad.from_plan(changed, preview_eps, plan["weeks"][0], preview_blanks)
                preview_note = (f"Preview only · {len(moves)} transfer{'s' if len(moves) != 1 else ''} · {analysis.transfer_cost(len(moves), free_ts)}-point hit."
                                if transfer_lineup else "Transfer preview unavailable: a legal, affordable squad and supported projections are required.")
                if report:
                    fplapi.note("transfer preview", bool(transfer_lineup), "Recommended moves verified" if transfer_lineup else preview_note)
            except fplapi.FplError as ex:
                preview_note = "Transfer preview unavailable: incoming player history could not be loaded."
                if report:
                    fplapi.note("transfer preview", False, str(ex)[:120])

        def team_pitch(team, scores, incoming_ids=()):
            if not team:
                return '<p class="lineup-unavailable">Suggested XI unavailable. Supported single-fixture projections for the squad are required. Your published team remains available in Season and Last gameweek.</p>'
            # select() permits missing scores only for confirmed blanks.
            team_eps = [(r, scores.get(r.element["id"], {"total": 0.0})) for r in team["xi"] + team["bench"]]
            return pick_team_pitch(team["xi"], team["bench"], ctx, badges, shirts,
                                   team["captain"], team["vice"], proj, market, next_gw, team_eps, incoming_ids)

        def team_note(team, label):
            if not team:
                return "Suggested XI unavailable: supported projections are required."
            note = f"{label} · {'–'.join(map(str, team['formation']))}"
            if label == "Transfer preview" and hit:
                note += f" · {hit}-point hit"
            return note + (f" · {chip_note}" if chip_note else "")

        def team_brief(team):
            if not team or action.get("chip") == "freehit":
                return {}
            player = next(r for r in team["xi"] if r.element["id"] == team["captain"])
            return {"captain": player.name, "captain_id": player.element["id"]}

        owned_total = next_squad.projected_total(owned_lineup, eps_by_id, blank_ids, action.get("chip"))
        transfer_total = next_squad.projected_total(transfer_lineup, preview_eps, preview_blanks, action.get("chip"))
        hit = analysis.transfer_cost(len(moves), free_ts) if transfer_lineup else 0
        week_projection = {"owned": owned_total, "transfers": transfer_total - hit if transfer_total is not None else None,
                           "gain": transfer_total - owned_total - hit if transfer_total is not None and owned_total is not None else None,
                           "hit": hit}

        # The faces and crests the Squad tab's move and captain cards stand on.
        # Each move carries figures, not a sentence: the two players' next
        # opponents, form and one chance figure. The move's gain is one figure
        # for the whole move, in the brief's head.
        brief_moves = []
        for move in moves:
            out_el, in_el = move["out"].element, move["in"]
            brief_moves.append({
                "out_id": out_el["id"], "out_name": out_el["web_name"],
                "out_photo": photos.get(out_el["id"]),
                "in_id": in_el["id"], "in_name": in_el["web_name"],
                "in_photo": fplapi.photo_data_uri(in_el, big=True),
                "in_club": ctx.team_name(in_el["team"]), "in_price": in_el["now_cost"] / 10,
                "opp": next_opponent(ctx, in_el["team"], next_gw, badges),
                "out_opp": next_opponent(ctx, out_el["team"], next_gw, badges),
                "figs": (player_figures(ctx, out_el, next_gw, proj, market),
                         player_figures(ctx, in_el, next_gw, proj, market)),
            })
        captains = {}
        for mode, team, scores in (("owned", owned_lineup, eps_by_id),
                                   ("transfers", transfer_lineup, preview_eps)):
            if not team or action.get("chip") == "freehit":
                continue
            player = next(r for r in team["xi"] if r.element["id"] == team["captain"])
            ep = scores.get(player.element["id"]) or {}
            captains[mode] = {
                "id": player.element["id"], "name": player.name,
                "photo": fplapi.photo_data_uri(player.element, big=True),
                "opp": next_opponent(ctx, player.element["team"], next_gw, badges),
                "xp": ep.get("total"),
            }

        return {
            "next_action": action, "plan_data": plan,
            "plan": plan_card(plan, ctx, shirts, badges, photos, keepable),
            "pick_pitch": team_pitch(owned_lineup, eps_by_id),
            "transfer_pick_pitch": team_pitch(transfer_lineup, preview_eps, {r.element["id"] for r in preview_reports}) if transfer_lineup else "",
            "owned_brief": team_brief(owned_lineup),
            "transfers_brief": team_brief(transfer_lineup),
            "week_projection": week_projection,
            "brief_moves": brief_moves,
            "captains": captains,
            "chip_note": chip_note,
            "owned_lineup_note": team_note(owned_lineup, "Current squad"),
            "transfer_lineup_note": team_note(transfer_lineup, "Transfer preview"),
            "transfer_preview_note": preview_note,
            "chip_planner": chip_planner_card(fh, tc, bb, wc, used, xi, bench,
                                              ctx, badges, shirts, proj, market,
                                              next_gw, plan=plan),
        }, preview_reports, preview_eps

    keeps = (plan or {}).get("keeps", {})

    def keepable(kept, shown):
        return {m["out"] for w in shown["weeks"] for m in w["moves"]
                if tuple(sorted({*kept, m["out"]})) in keeps}

    decided, signings, signing_eps = plan_sections(
        plan, keepable((), plan) if plan else (), report=True)
    kept_sections = {}
    for kept, other in keeps.items():
        kept_sections[kept], more, eps = plan_sections(other, keepable(kept, other))
        signings += more
        signing_eps = {**eps, **signing_eps}

    plan_moves = {(m["out"], m["in"]) for w in (plan or {}).get("weeks", []) for m in w["moves"]}
    end_gw = plan["weeks"][-1]["gw"] if plan and plan.get("weeks") else None
    return {
        "ctx": ctx,
        **decided,
        "keeps": kept_sections,
        "squad_ids": [r.element["id"] for r in xi + bench],
        "plan_kits": plan_kits([plan, *keeps.values()], ctx, shirts, badges) if plan else "",
        "deck": components.transfer_deck(
            swaps, pairings, pair_hit, end_gw=end_gw, plan_moves=plan_moves,
            kneejerk={"id": kj["id"], "points": kj["points"], "gw": gw} if kj else None),
        "captain_summary": cap_matrix["candidates"][0] if cap_matrix and advice_supported else None,
        "gw": gw,
        "team_name": meta.get("name", "My team"),
        "manager": f"{meta.get('player_first_name', '')} "
                   f"{meta.get('player_last_name', '')}".strip(),
        "entry_history": picks.get("entry_history", {}),
        "league_name": league_name,
        "standings": [{"rank": r["rank"], "name": r["entry_name"], "total": r["total"],
                       "mine": r["entry"] == entry_id} for r in rows],
        "my_xgi": my_xgi,
        "xgi_note": xgi_note,
        "pitch": pitch(xi, bench, ctx, badges, shirts, cap, vice, gw=gw),
        "captaincy": captaincy_card(cap_matrix),
        "squad_table": squad_table(xi + bench, ctx, cap, vice, eps_by_id=eps_by_id),
        "ticker": ticker.fixture_ticker(xi + bench, ctx, proj, next_gw,
                                        market=market),
        "fixture_runs": ticker.fixture_run_summary(xi + bench, ctx, proj,
                                                    market, next_gw, weeks=6,
                                                    badges=big_badges,
                                                    lenses=scout.fixture_lenses(scout_fixtures, 6)),
        "profiles": playerprofile.build(
            ctx, scout_live, proj, next_gw, market, baselines, scout_priors, profile_badges,
            eps=signing_eps or eps_by_id,
            reports={**reports, **{r.element["id"]: r for r in signings}},
            pools=scout_pools),
        "findings": team_news(list(reports.values()), ctx,
                              xi_ids={r.element["id"] for r in xi}),
        "price_watch": price_watch_card(pw),
        "league_table": league_table(rows, squads, ctx, entry_id) if rows else "",
        "position_chart": league_position_card(
            league_position_series(histories, my_name)),
        "template": template_pitch(tpl, ctx, shirts, my_name),
        "differentials": differential_card(own, by_name, ctx, my_name, league_photos),
        "watchlist": differential_watchlist_card(
            watchlist_rows, league_photos, transfers.TRANSFER_HORIZON_WEEKS,
            len(by_name)),
        "rivals": rivals_card(rivals_rows, rivals_window_rows,
                              max(0, len(by_name) - 1), league_photos,
                              weeks=RIVALS_WINDOW_WEEKS),
        "elite": cards_top10k.section(elite_res, top10k_photos),
        "chips": chips_table(histories) if histories else "",
        "season": season_section(season_review),
        "scout": scout_section(scout_pools, scout_fixtures, set(squad_ids),
                               feature=cards_top10k.section(elite_res, top10k_photos)),
        "next_gw": next_gw,
        "projections": projections_export(ctx, proj if advice_supported else {},
                                          next_gw if advice_supported else None,
                                          market if advice_supported else {}, baselines, eps_by_id if advice_supported else {}),
        "widget": widget_feed.export(ctx, next_gw if advice_supported else None,
                                     decided["next_action"] if advice_supported else {}, decided["captains"],
                                     xi, bench, pw),
        "overall_rank": meta.get("summary_overall_rank"),
        "gw_average": gw_average,
        "rank_move": rank_move,
        "verdict": verdict,
        "next_line": next_week_line(ctx, xi, eps, next_gw) if advice_supported else "",
        "projected_xi": owned_lineup["value"] if owned_lineup else None,
        "sell_value": total_sell,
        # Anyone you would want to know about before the deadline, each with
        # the reason. A tile that names a player and not what is wrong with
        # him sends you hunting through three cards to find out.
        "attention": [
            (r.name, (r.availability[0] or "predicted bench"))
            for r in xi
            if r.availability[0] or ctx.is_predicted(r.element) is False
        ],
        "generated": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        "generated_iso": datetime.now(timezone.utc).isoformat(),
        "source_health": dict(fplapi.HEALTH),
    }
