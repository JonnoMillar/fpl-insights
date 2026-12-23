"""The top-10k section on the Squad tab: what a sample of the top 10,000 own,
set against your squad. No boxes: each finding gets its own form. Their
favourites you lack stand on a line, the rest sit on one ownership scale,
and captaincy is a share bar, so it cannot be read as a missing player."""

import components
from cards_common import e, hook, icon

CHIP_NAMES = {"3xc": "Triple captain", "bboost": "Bench boost",
              "freehit": "Free hit", "wildcard": "Wildcard"}
STARS = 3
FAVOURITE = 40      # share of the top 10k that makes a player one of theirs


def picks(res):
    """The players each block shows, so the build knows whose portraits to load."""
    missing = sorted(res["elite_edge"], key=lambda r: -r["elite"])
    return {
        "stars": missing[:STARS],
        "also": missing[STARS:STARS + 5],
        "only": res["against"][:4],
        "shared": [r for r in res["rows"] if r["mine"] and r["elite"] >= FAVOURITE][:8],
        "captain": res["captains"][:1],
    }


def _face(r, photos, size):
    src = photos.get(r["id"])
    if not src:
        return f'<span class="face face-blank {size}">{e(r["name"][:1])}</span>'
    return f'<img class="face {size}" src="{src}" {hook(r["id"], r["name"])}>'


def _name(r):
    return (f'<button type="button" class="player-link" data-player="{r["id"]}">'
            f'{e(r["name"])}</button>')


def _star(r, photos, n):
    """A player standing on the line, their top-10k share set huge behind them."""
    src = photos.get(r["id"])
    cut = f'<img class="cut" src="{src}" {hook(r["id"], r["name"])}>' if src else ""
    return (
        f'<figure class="t10-star{" t10-lead" if n == 0 else ""}">'
        f'<div class="t10-stand"><span class="t10-pct">{r["elite"]}<small>%</small></span>{cut}</div>'
        f'<figcaption><span class="t10-name disp">{_name(r)}</span>'
        f'<span>{e(r["team"])} &middot; {r["price"]:.1f}m</span>'
        f'<span>Everyone <b>{r["overall"]}%</b></span></figcaption></figure>'
    )


def _track(r, photos):
    """One player on the 0-100 scale: a ring where everyone is, their face
    where the top 10k are, and a line between (dashed when they own less)."""
    lo, hi = sorted((r["elite"], r["overall"]))
    less = " t10-less" if r["elite"] < r["overall"] else ""
    return (
        f'<li class="t10-row{less}"><span class="t10-who">{_name(r)}</span>'
        f'<span class="t10-track" style="--top:{r["elite"]};--all:{r["overall"]}">'
        f'<i class="t10-gap" style="left:{lo}%;width:{hi - lo}%"></i><i class="t10-ring"></i>'
        f'<span class="t10-dot">{_face(r, photos, "t10-sm")}</span></span>'
        f'<span class="t10-num"><b>{r["elite"]}%</b><small>v {r["overall"]}%</small></span></li>'
    )


def _scale(groups, photos):
    body = "".join(
        f'<h3 class="lab">{label}</h3><ul>{"".join(_track(r, photos) for r in rows)}</ul>'
        for label, rows in groups if rows)
    if not body:
        return ""
    return (
        '<div class="t10-scale"><p class="t10-key"><span><i class="t10-key-top"></i>Top 10k</span>'
        '<span><i class="t10-key-all"></i>Everyone</span></p>'
        f'{body}<p class="t10-axis" aria-hidden="true"><span><i>0</i><i>25</i><i>50</i><i>75</i><i>100%</i></span></p></div>'
    )


def _captaincy(res, photos, rows):
    if not rows:
        return ""
    top = rows[0]
    others = res["captains"][1:3]
    segments = f'<i style="flex:{top["captain_pct"]:.1f}"></i>' + "".join(
        f'<i style="flex:{o["captain_pct"]:.1f}"></i>' for o in others)
    rest = 100 - sum(o["captain_pct"] for o in [top, *others])
    if rest >= 0.5:
        segments += f'<i style="flex:{rest:.1f}"></i>'
    also = " &middot; ".join(f"{e(o['name'])} {o['captain_pct']:.0f}%" for o in others)
    return (
        f'<div class="t10-captain"><h3 class="lab">{icon("captain")} Who they captained</h3>'
        f'<p>{_face(top, photos, "t10-md")}<b class="tnum">{top["captain_pct"]:.0f}%</b>'
        f'<span>{_name(top)}<small>{also}</small></span></p>'
        f'<div class="t10-share" aria-hidden="true">{segments}</div></div>'
    )


def _chips(res):
    rows = [(k, v) for k, v in sorted(res["chips"].items(), key=lambda kv: -kv[1]) if v][:3]
    if not rows:
        return ""
    items = "".join(
        f'<li><span class="t10-ringchart" style="--v:{v}"><b>{v}%</b></span>'
        f'{e(CHIP_NAMES.get(k, k))}</li>' for k, v in rows)
    return f'<div class="t10-chips"><h3 class="lab">Chips they played</h3><ul>{items}</ul></div>'


def section(res, photos):
    """Nothing at all without data."""
    if not res:
        return ""
    p = picks(res)
    big = sum(1 for r in res["elite_edge"] if r["elite"] >= 50)
    if big:
        title = f"{big} top-10k favourite{'s' if big > 1 else ''} you don&rsquo;t own"
    else:
        title = "What the top 10k own"
    about = (
        f"A random sample of the top 10,000 as ranked after gameweek "
        f"{res['cohort_event']}, with their squads for gameweek {res['event']}. "
        f"Each share is within about {res['moe']:.0f} points."
    )
    stars = "".join(_star(r, photos, n) for n, r in enumerate(p["stars"]))
    shared = "".join(
        f'<li>{_face(r, photos, "t10-lg")}<b>{r["elite"]}%</b>{_name(r)}</li>' for r in p["shared"])
    if shared:
        shared = f'<div class="t10-shared"><h3 class="lab">Favourites you already own</h3><ul>{shared}</ul></div>'

    return (
        '<section class="t10" id="top10k" tabindex="-1">'
        f'<div class="card-head t10-head"><h2 class="disp">{title}{components.info_btn()}</h2>'
        f'<span class="subvis">GW{res["event"]} &middot; {res["managers"]:,} managers</span>'
        f'<span class="sub" hidden>{e(about)}</span></div>'
        + (f'<div class="t10-stars">{stars}</div>' if stars else "")
        + '<div class="t10-split">'
        + _scale((("Also missing", p["also"]), ("Yours they avoid", p["only"])), photos)
        + f'<div class="t10-side">{_captaincy(res, photos, p["captain"])}{_chips(res)}</div></div>'
        + shared
        + '<details class="collapsible t10-all"><summary class="card-head"><h2>All ownership</h2></summary>'
        f'<div>{_table(res["rows"][:30])}</div></details></section>'
    )


def _table(rows):
    body = "".join(
        f'<tr{" class=me" if r["mine"] else ""}><td><b>{e(r["name"])}</b>'
        f'{" <small>yours</small>" if r["mine"] else ""}</td>'
        f'<td class="num" data-v="{r["elite"]}">{r["elite"]}%</td>'
        f'<td class="num" data-v="{r["overall"]}">{r["overall"]}%</td>'
        f'<td class="num" data-v="{r["edge"]}">{r["edge"]:+d}</td></tr>'
        for r in rows)
    return (
        '<div class="scroll"><table class="tk" data-sortable><thead><tr>'
        '<th scope="col" class="sortable">Player</th>'
        '<th scope="col" class="num sortable">Top 10k</th>'
        '<th scope="col" class="num sortable">Everyone</th>'
        '<th scope="col" class="num sortable">Gap</th>'
        f"</tr></thead><tbody>{body}</tbody></table></div>"
    )

