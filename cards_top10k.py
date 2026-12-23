"""The top-10k section on the Squad tab: what a sample of the top 10,000 own,
set against your squad. Read top to bottom it goes from the loudest finding
(their favourites you lack) to the full table."""

import components
from cards_common import e, hook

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
        return f'<span class="face face-blank t10-{size}">{e(r["name"][:1])}</span>'
    return f'<img class="face t10-{size}" src="{src}" {hook(r["id"], r["name"])}>'


def _cut(r, photos):
    src = photos.get(r["id"])
    return f'<img class="cut" src="{src}" {hook(r["id"], r["name"])}>' if src else ""


def _name(r):
    return (f'<button type="button" class="player-link" data-player="{r["id"]}">'
            f'{e(r["name"])}</button>')


def _versus(r):
    """Top 10k as the bar, everyone as the notch on it; both printed too."""
    return (f'<span class="t10-bar" aria-hidden="true"><i style="width:{r["elite"]}%"></i>'
            f'<b style="left:{r["overall"]}%"></b></span>')


def _star(r, photos, n):
    return (
        f'<figure class="t10-star{" t10-lead" if n == 0 else ""}">{_cut(r, photos)}'
        f'<figcaption><span class="t10-pct">{r["elite"]}<small>%</small></span>'
        f'<span class="t10-name disp">{_name(r)}</span>'
        f'<span class="t10-meta">{e(r["team"])} &middot; {r["price"]:.1f}m</span>'
        f'{_versus(r)}<span class="t10-meta">Everyone {r["overall"]}%</span>'
        "</figcaption></figure>"
    )


def _rows(rows, photos, bars=True):
    return "".join(
        f'<li>{_face(r, photos, "md")}<span class="t10-who">{_name(r)}'
        f'<small>Everyone {r["overall"]}%</small>{_versus(r) if bars else ""}</span>'
        f'<span class="t10-num">{r["elite"]}%</span></li>'
        for r in rows)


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

    captain = ""
    for r in p["captain"]:
        others = " &middot; ".join(
            f"{e(o['name'])} {o['captain_pct']:.0f}%" for o in res["captains"][1:3])
        chips = "".join(
            f'<li><b>{v}%</b><span>{e(CHIP_NAMES.get(k, k))}</span></li>'
            for k, v in sorted(res["chips"].items(), key=lambda kv: -kv[1])[:2] if v)
        captain = (
            f'<div class="t10-box t10-cap">{_cut(r, photos)}<h3 class="lab">Their captain</h3>'
            f'<span class="t10-pct">{r["captain_pct"]:.0f}<small>%</small></span>'
            f'<span class="t10-name disp">{_name(r)}</span>'
            f'<span class="t10-meta">{others}</span>'
            + (f'<h3 class="lab">Chips played</h3><ul class="t10-chips">{chips}</ul>' if chips else "")
            + "</div>")

    def box(label, rows, cls="", bars=True):
        if not rows:
            return ""
        return (f'<div class="t10-box {cls}"><h3 class="lab">{label}</h3>'
                f'<ul class="t10-list">{_rows(rows, photos, bars)}</ul></div>')

    shared = "".join(
        f'<li>{_face(r, photos, "lg")}<b>{r["elite"]}%</b>{_name(r)}</li>' for r in p["shared"])
    if shared:
        shared = (f'<div class="t10-box t10-shared"><h3 class="lab">Favourites you already own</h3>'
                  f'<ul>{shared}</ul></div>')

    return (
        '<section class="t10" id="top10k" tabindex="-1">'
        f'<div class="card-head t10-head"><h2 class="disp">{title}{components.info_btn()}</h2>'
        f'<span class="subvis">GW{res["event"]} &middot; {res["managers"]:,} managers</span>'
        f'<span class="sub" hidden>{e(about)}</span></div>'
        + (f'<div class="t10-stars">{stars}</div>' if stars else "")
        + '<div class="t10-grid">'
        + captain
        + box("Also missing", p["also"])
        + box("Yours they avoid", p["only"], "t10-only")
        + "</div>" + shared
        + '<details class="card collapsible t10-all"><summary class="card-head"><h2>All ownership</h2></summary>'
        f'<div class="card-body">{_table(res["rows"][:30])}</div></details></section>'
    )
