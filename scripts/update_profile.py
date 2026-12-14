#!/usr/bin/env python3
"""Build self-contained profile cards from public GitHub data. Python stdlib only."""

import argparse
import datetime as dt
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
import math
import textwrap
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def esc(value):
    return html.escape(str(value), quote=True)


def text(x, y, value, size=16, color="#fff", weight=400, extra=""):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-weight="{weight}" {extra}>{esc(value)}</text>'
    )


def rect(x, y, w, h, fill="#141419", radius=10, stroke=None, extra=""):
    border = f' stroke="{stroke}" stroke-width="1"' if stroke else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
        f'fill="{fill}"{border} {extra}/>'
    )


def statistics(snapshot):
    days = snapshot["contributions"]
    longest = current = 0
    for day in days:
        current = current + 1 if day["count"] else 0
        longest = max(longest, current)
    return [
        (sum(day["count"] for day in days), "CONTRIBUTIONS"),
        (sum(day["count"] > 0 for day in days), "ACTIVE DAYS"),
        (longest, "LONGEST STREAK"),
    ]


class ContributionParser(HTMLParser):
    """Join public calendar cells with their human-readable tooltip counts."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.tooltip = None
        self.buffer = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("td", "rect") and attrs.get("data-date"):
            self.cells[attrs["id"]] = {
                "date": attrs["data-date"],
                "level": int(attrs.get("data-level", 0)),
            }
        if tag == "tool-tip" and attrs.get("for"):
            self.tooltip = attrs["for"]
            self.buffer = []

    def handle_data(self, data):
        if self.tooltip is not None:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tooltip is not None:
            self.tooltips[self.tooltip] = " ".join(self.buffer)
            self.tooltip = None

    def records(self):
        days = []
        for key, cell in self.cells.items():
            tip = self.tooltips.get(key, "").strip()
            match = re.match(r"([\d,]+)\s+contributions?\b", tip, re.I)
            if match:
                count = int(match.group(1).replace(",", ""))
            elif re.match(r"No contributions\b", tip, re.I) or cell["level"] == 0:
                count = 0
            else:
                raise ValueError("A contribution count could not be read for " + cell["date"])
            if not 0 <= cell["level"] <= 4:
                raise ValueError("Unexpected contribution intensity")
            days.append({**cell, "count": count})
        days.sort(key=lambda day: day["date"])
        return days


def get(url, json_result=True):
    headers = {"User-Agent": "Abdul-Basit-GitHub-Profile/1.0"}
    if urllib.parse.urlparse(url).hostname == "api.github.com":
        headers["Accept"] = "application/vnd.github+json"
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=40) as response:
        content = response.read(5_000_001)
    if len(content) > 5_000_000:
        raise ValueError("GitHub response exceeds the expected size")
    return json.loads(content) if json_result else content.decode("utf-8")


def fetch_snapshot(profile):
    username = profile["username"]
    parser = ContributionParser()
    parser.feed(get(f"https://github.com/users/{username}/contributions", False))
    records = parser.records()
    if len(records) < 300:
        raise ValueError("GitHub did not return a complete contribution calendar")
    today = dt.datetime.now(dt.timezone.utc).date()
    records = [d for d in records if today - dt.timedelta(days=364)
               <= dt.date.fromisoformat(d["date"]) <= today]
    if not records or len(records) < 350:
        raise ValueError("The public calendar does not cover the expected year")
    return {
        "username": username,
        "refreshed_date": today.isoformat(),
        "contributions": records,
    }


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as stream:
        stream.write(content)
        temporary = Path(stream.name)
    os.replace(temporary, path)


GOLD, WHITE, MUTED = "#f4c577", "#faf8f3", "#b1b4c2"
RULE = "#303039"
MONO = 'font-family="Consolas, Liberation Mono, monospace" letter-spacing="1.4"'
ICON = {
    "signal": "M2 20v-3h2v3zM8 20v-8h2v8zM14 20V7h2v13zM20 20V3h2v17z",
    "video": "M3 5h12v14H3zM15 10l6-4v12l-6-4M7 9l4 3-4 3z",
    "leaf": "M20 3C15 6 2 2 4 14c1 8 15 8 16-11ZM3 21 15 9",
    "phone": "M7 3 4 4Q1 6 7 15t13 5l1-4-5-2-2 2-6-6 2-2z",
    "server": "M3 3h18v7H3zM3 14h18v7H3zM7 6.5h1M7 17.5h1M12 6.5h5M12 17.5h5",
    "branch": "M6 8v8m0 0c0-6 12-1 12-8M3 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 19a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    "globe": "M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0M2 12h20M12 2q-8 10 0 20 8-10 0-20",
    "window": "M2 4h20v16H2zM2 9h20M6 6.5h.1M10 6.5h.1M8 9v11",
    "book": "M4 19V5a2 2 0 0 1 2-2h13v14H6a2 2 0 0 0 0 4h13M9 3v7l2-2 2 2V3",
    "lock": "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
    "blocked": "M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0M5 5l14 14",
    "layers": "M2 8 12 3l10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5",
    "code": "M7 6l-5 6 5 6M17 6l5 6-5 6M14 3l-4 18",
    "arrow": "M5 19 19 5M6 5h13v13",
}


def icon(name, x, y, scale, color):
    return (f'<path d="{ICON[name]}" transform="translate({x} {y}) scale({scale})" '
            f'fill="none" stroke="{color}" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>')


def svg(w, h, title, parts, defs="", bg="#111218"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">\n'
            f'<title>{esc(title)}</title><defs><clipPath id="box"><rect width="{w}" height="{h}" rx="18"/></clipPath>{defs}</defs>\n'
            '<g clip-path="url(#box)" font-family="Arial, Helvetica, sans-serif">'
            + rect(0, 0, w, h, bg, 0) + "\n" + "\n".join(parts) +
            rect(.5, .5, w-1, h-1, "none", 18, RULE) + "</g></svg>\n")


def gold_knot():
    def point(t):
        return 42*(math.sin(t)+2*math.sin(2*t)), 42*(math.cos(t)-2*math.cos(2*t))

    def tangent(t):
        return 42*(math.cos(t)+4*math.cos(2*t)), 42*(-math.sin(t)+4*math.sin(2*t))

    def pair(p):
        return f"{p[0]:.2f},{p[1]:.2f}"

    start = -math.pi/3
    step = math.pi/12
    path = "M" + pair(point(start))
    for i in range(8):
        a, b = start + i*step, start + (i+1)*step
        c = [v+d*step/3 for v,d in zip(point(a), tangent(a))]
        e = [v-d*step/3 for v,d in zip(point(b), tangent(b))]
        path += " C" + " ".join(map(pair, (c, e, point(b))))
    finishes = [
        (50, "#140d07"), (48, "#9c6736"), (46, "url(#foil)"),
        (43, "#624119"), (41, "url(#foil)"), (37, "#5c3615"),
        (36, "url(#foil)"), (32, "#593710"), (31, "url(#foil)"),
        (27, "#643e18"), (26, "url(#foil)"), (22, "#6a4018"),
        (21, "url(#foil)"), (17, "#764920"), (16, "url(#foil)"),
        (12, "#75441b"), (11, "url(#foil)"), (7, "#7b4c15"), (6, "url(#foil)"),
        (2, "#805120"), (1, "url(#foil)"),
    ]
    ribbon = "".join(f'<use xlink:href="#curve" stroke-width="{s}" stroke="{c}"/>' for s,c in finishes)
    return f"""<linearGradient id="foil" x1="0" y1=".25" x2="1" y2=".75">
    <stop stop-color="#fff7c9"/><stop offset=".09" stop-color="#eaac52"/>
    <stop offset=".24" stop-color="#6d3e17"/><stop offset=".36" stop-color="#dda153"/>
    <stop offset=".52" stop-color="#fff8cd"/><stop offset=".61" stop-color="#ffe4a0"/>
    <stop offset=".78" stop-color="#b9722c"/><stop offset=".91" stop-color="#75461d"/>
    <stop offset="1" stop-color="#fff0ab"/></linearGradient>
    <path id="curve" d="{path}" fill="none"/>
    <g id="ribbon" stroke-linecap="round">{ribbon}</g>
    <clipPath id="seam"><rect x="0" y="-100" width="154" height="180"/></clipPath>"""


def hero(profile, mobile=False):
    w, h = (460, 276) if mobile else (960, 300)
    x = 25 if mobile else 44
    defs = gold_knot() + """
    <radialGradient id="glow"><stop stop-color="#654624"/><stop offset=".52" stop-color="#30241d"/><stop offset="1" stop-color="#101115" stop-opacity="0"/></radialGradient>
    <pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="4" cy="4" r=".8" fill="#ecd4a2" opacity=".2"/></pattern>
    <style>@media (prefers-reduced-motion:no-preference){.orbit{animation:spin 90s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}}</style>"""
    art = "translate(375 89) scale(.48)" if mobile else "translate(755 157) scale(.91)"
    parts = [f'<g transform="{art}"><circle r="315" fill="url(#glow)"/>',
             '<circle r="265" fill="url(#grid)"/><g class="orbit">',
             '<circle r="168" fill="none" stroke="#e6c587" opacity=".26"/>',
             '<circle r="190" fill="none" stroke="#e6c587" stroke-dasharray="1 10" opacity=".6"/>',
             '<path d="M-238 0H238M0-230V230" stroke="#f0c994" opacity=".16"/>']
    for angle in (32, 142, 226, 324):
        parts.append(f'<g transform="rotate({angle}) translate(168 0)"><path d="M0-9 2-2 9 0 2 2 0 9-2 2-9 0-2-2Z" fill="#ffe7ac"/></g>')
    parts += ['</g><g transform="rotate(-16)">',
              '<use xlink:href="#ribbon"/><use xlink:href="#ribbon" transform="rotate(120)"/>',
              '<use xlink:href="#ribbon" transform="rotate(240)"/>',
              '<g clip-path="url(#seam)"><use xlink:href="#ribbon"/></g></g></g>']
    parts += [f'<g transform="translate({x} {28 if mobile else 42})"><path d="M0 25 12 0h6L6 25zm10 0L21 0h8q11 1 6 12 6 13-8 13zm9-5h8q6 0 3-5h-8zm5-10h5q6-5-2-5h-1z" fill="{GOLD}" fill-rule="evenodd"/></g>',
              text(x+49, 46 if mobile else 61, "@"+profile["username"].upper(), 14, GOLD, 700, MONO),
              text(x-2, 120 if mobile else 156, profile["name"], 48 if mobile else 78, WHITE, 700, 'letter-spacing="-2.5"'),
              text(x, 160 if mobile else 201, profile["education"]+"   /   "+profile["location"], 19 if mobile else 22, GOLD, 500)]
    for i,line in enumerate(textwrap.wrap(profile["bio"], 43 if mobile else 62)):
        parts.append(text(x, (206 if mobile else 247) + 25*i, line, 18 if mobile else 19, MUTED))
    return svg(w, h, profile["name"]+" · "+profile["bio"], parts, defs, "#0e0f13")
def overview(data, mobile=False):
    w, h = (460, 178) if mobile else (960, 118)
    parts = []
    fields = [("public", "book", "#7cdec5"), ("private", "lock", "#b8abff"),
              ("blocked", "blocked", "#ffab91"), ("total", "layers", GOLD)]
    for i, (key, glyph, color) in enumerate(fields):
        x = 26 + (i % 2 * 230 if mobile else 240*i)
        y = (i//2)*89 if mobile else 12
        if i:
            parts.append(rect(x-26, y+14, 1, 62, RULE, 0))
        parts.extend([icon(glyph, x, y+31, 1.15, color),
                      text(x+47, y+36, key.upper(), 14, MUTED, 600, MONO),
                      text(x+46, y+71, f'{data[key]:,}', 32, WHITE, 700)])
    if mobile:
        parts.append(rect(17, 89, 426, 1, RULE, 0))
    return svg(w, h, " · ".join(f"{data[k]} {k}" for k, _, _ in fields), parts)


def card(profile, repo, mobile=False):
    name = repo["name"]
    title, description, glyph, color = profile["projects"].get(
        name, [name, repo["description"], "code", GOLD])
    language = repo["language"] or ("Fork" if repo["fork"] else "Repository")
    date = dt.date.fromisoformat(repo["created_at"][:10])
    if not description:
        description = f'{"Forked" if repo["fork"] else "Created"} {date:%B %Y}'
    desc = " ".join(description.split())
    defs = f'<radialGradient id="light"><stop stop-color="{color}" stop-opacity=".14"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
    w, h = (220, 154) if mobile else (470, 165)
    parts = [f'<circle cx="34" cy="0" r="{w*.6}" fill="url(#light)"/>',
             icon(glyph, 20, 21, 1 if mobile else 1.1, color), icon("arrow", w-45, 22, .87, MUTED)]
    if mobile:
        lines = textwrap.wrap(title, 17, max_lines=2, placeholder="…")
        for i, line in enumerate(lines):
            parts.append(text(18, 78+22*i, line, 17, WHITE, 700, 'letter-spacing="-.4"'))
        parts.append(text(19, 131, language[:20], 14, color, 500))
    else:
        label = textwrap.shorten(language, 22, placeholder="…")
        title_line = title if len(title) <= 29 else title[:28]+"…"
        parts += [text(60, 41, label.upper(), 13, color, 600, MONO),
                  text(21, 88, title_line, min(25, int(590/len(title_line))), WHITE, 700, 'letter-spacing="-.6"')]
        for i, line in enumerate(textwrap.wrap(desc, 48, max_lines=2, placeholder="…")):
            parts.append(text(22, 120+i*22, line, 16, MUTED))
    return svg(w, h, title+". "+desc, parts, defs)


def stack(profile, mobile=False):
    w, h = (460, 112) if mobile else (960, 74)
    skills = profile["skills"]
    parts = []
    for i, label in enumerate(skills):
        divisor = 3 if mobile else len(skills)
        row = i//divisor
        cols = min(divisor, len(skills) - row*divisor)
        x = w/cols * (i % divisor + .5)
        y = 34+row*52 if mobile else 43
        if i%divisor:
            parts.append(rect(int(x-w/cols/2), y-18, 1, 25, RULE, 0))
        parts.append(text(x, y, label, 18 if mobile else 19, GOLD, 600, 'text-anchor="middle"'))
    return svg(w, h, ", ".join(skills), parts)


def activity(snapshot, mobile=False):
    w, h = (460, 109) if mobile else (960, 114)
    parts = []
    for i, (count, label) in enumerate(statistics(snapshot)):
        x = w*(i+.5)/3
        parts += [text(x, 52, f"{count:,}", 29 if mobile else 34, GOLD, 700, 'text-anchor="middle"'),
                  text(x, 81, label, 12 if mobile else 15, MUTED, 600, 'text-anchor="middle"')]
    return svg(w, h, " · ".join(f"{v} {k.lower()}" for v,k in statistics(snapshot)), parts)


def calendar(snapshot, mobile=False):
    palette = ["#24252c", "#624323", "#a66b2c", "#e6a64a", "#ffe4a0"]
    w, h = (460, 352) if mobile else (960, 209)
    points = snapshot["contributions"]
    start = dt.date.fromisoformat(points[0]["date"])
    start -= dt.timedelta(days=start.weekday())
    parts = []
    for day in points:
        when = dt.date.fromisoformat(day["date"])
        col, row = divmod((when-start).days, 7)
        segment, slot = divmod(col, 27 if mobile else 54)
        step = 15 if mobile else 17
        x = (28 if mobile else 29) + slot*step
        y = 46 + segment*146
        if 1 <= when.day <= 7 and row == 0 and slot < (26 if mobile else 52):
            parts.append(text(x, y-13, when.strftime("%b"), 13, MUTED))
        parts.append(rect(x, y+row*step, step-3, step-3, palette[day["level"]], 2))
    parts += [text(28, h-17, start.strftime("%b %Y")+"  –  "+dt.date.fromisoformat(points[-1]["date"]).strftime("%b %Y"), 14, MUTED),
              text(w-202, h-17, "Less", 14, MUTED), text(w-59, h-17, "More", 14, MUTED)]
    for level,color in enumerate(palette):
        parts.append(rect(w-160+level*19, h-29, 13, 13, color, 2))
    return svg(w, h, "Contribution calendar through "+points[-1]["date"], parts)


def picture(name, alt, width="100%"):
    small = "mobile-"+name if name.startswith("repo-") else name+"-mobile"
    return (f'<picture><source media="(max-width: 600px)" srcset="./assets/{small}.svg">'
            f'<img width="{width}" src="./assets/{name}.svg" alt="{esc(alt)}"></picture>')


def build(profile, snapshot, data):
    user = profile["username"]
    if snapshot["username"] != user:
        raise ValueError("Wrong contribution owner")
    url = f"https://github.com/{user}"
    title = profile["name"]+" · "+profile["education"]+" / "+profile["location"]+". "+profile["bio"]
    counts = " · ".join(f'{data[key]} {key}' for key in ("public", "private", "blocked", "total"))
    blocks = [picture("hero", title), picture("repository-overview", counts),
              f'<p align="center"><a href="{url}?tab=repositories">Repositories</a> &nbsp; · &nbsp; '
              f'<a href="{url}/{user}">Profile source</a> &nbsp; · &nbsp; '
              f'<a href="{url}/{user}/actions/workflows/update-profile.yml">Refresh history</a></p>',
              "<h2>Public projects</h2>"]
    cards = {}
    for key, func, value in [("hero", hero, profile), ("repository-overview", overview, data),
                             ("stack", stack, profile), ("activity", activity, snapshot), ("calendar", calendar, snapshot)]:
        for mob in (False, True):
            cards[key + ("-mobile" if mob else "") + ".svg"] = func(value, mob)
    links = []
    for repo in data["projects"]:
        name = repo["name"]
        key = "repo-"+name
        for mob in (False, True):
            cards[("mobile-" if mob else "")+key+".svg"] = card(profile, repo, mob)
        alt = profile["projects"].get(name, [name, repo["description"]])[:2]
        links.append(f'<a href="{url}/{name}">'+picture(key, ". ".join(alt), "49%")+"</a>")
    for i in range(0, len(links), 2):
        blocks.append('<p align="center">'+'\n'.join(links[i:i+2])+'</p>')
    blocks.extend(["<h2>Tools I use</h2>", picture("stack", ", ".join(profile["skills"])),
                   "<h2>Contributions</h2>", picture("activity", " · ".join(f"{n} {k.lower()}" for n,k in statistics(snapshot))),
                   picture("calendar", "GitHub contribution calendar through "+snapshot["refreshed_date"]),
                   '<details><summary>How the numbers work</summary>\n\n'
                   f'<p>The public count includes the {len(links)} projects above and this profile repository. '
                   'GitHub blocks access to the repositories counted as blocked. Only the number of private repositories is shown. '
                   f'Private count verified on {data["verified_on"]}. '
                   f'<a href="{url}/{user}/blob/main/SETUP.md">Refresh details</a></p>\n\n</details>'])
    for filename, content in cards.items():
        atomic_write(ROOT/"assets"/filename, content)
    for path in (ROOT/"assets").glob("*.svg"):
        if path.name not in cards and path.name.startswith(("repo-", "mobile-repo-", "project-")):
            path.unlink()
    body = "\n\n".join(blocks)+"\n"
    atomic_write(ROOT/"README.md", body)
    preview = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(profile['name'])} · GitHub profile preview</title>
<style>
:root{{color-scheme:light dark}}body{{font:16px/1.45 system-ui;margin:0 auto;padding:16px;max-width:920px}}
h2{{font-size:22px;border-bottom:1px solid #85858555;padding-bottom:8px}}
p{{margin:12px 0}}img{{vertical-align:middle;margin:4px 0}}a{{color:#2274d5}}
@media(prefers-color-scheme:dark){{body{{background:#0d1117;color:#eee}}a{{color:#7cbcff}}}}
@media(max-width:600px){{body{{font-size:13px;padding:10px}}p{{margin:6px 0}}h2{{font-size:18px}}}}
</style></head><body><main>
{body}</main></body></html>
"""
    atomic_write(ROOT/"preview.html", preview)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--activity-only", action="store_true")
    args = parser.parse_args()
    profile = json.loads((ROOT/"profile.json").read_text())
    calendar_file = ROOT/"data/public-github.json"
    if not args.offline:
        atomic_write(calendar_file, json.dumps(fetch_snapshot(profile), indent=2)+"\n")
    if not args.activity_only:
        from repo_dashboard import refresh
        data = refresh(profile["username"], args.offline)
        build(profile, json.loads(calendar_file.read_text()), data)


if __name__ == "__main__":
    main()
