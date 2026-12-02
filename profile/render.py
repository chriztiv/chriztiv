#!/usr/bin/env python3
"""Build the profile. Set GITHUB_TOKEN for live statistics or STATIC=1 for stills."""

import base64
import calendar
import html
import io
import itertools
import json
import math
import os
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profile"
CARDS = PROFILE / "cards"
CFG = json.loads((PROFILE / "config.json").read_text(encoding="utf8"))
ICONS = json.loads((PROFILE / "icons.json").read_text(encoding="utf8"))
USER = os.environ.get("GITHUB_USERNAME") or CFG["username"]
STATIC = os.environ.get("STATIC") == "1"
OFFLINE = os.environ.get("PROFILE_OFFLINE") == "1"
TODAY = datetime.now(UTC).date()
BG, BORDER, INK, PAPER, MUTE = "#0F1012", "#26292E", "#201C19", "#F3EEE6", "#A29C94"
ORANGE, GOLD, GREEN, PINK = ACCENTS = ["#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"]
SOLIDS = [ORANGE, PINK, GREEN, GOLD]
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", GREEN, GOLD, ORANGE]
esc = html.escape


def fetch(url, payload=None, token=None):
    if OFFLINE:
        raise OSError("offline")
    headers = {"User-Agent": "chriztiv-profile", "Accept": "*/*"}
    if token:
        headers.update(
            Authorization=f"Bearer {token}", **{"Content-Type": "application/json"}
        )
    req = urllib.request.Request(url, headers=headers, data=payload)
    with urllib.request.urlopen(req, timeout=15) as response:
        return response.read()


def sample():
    days = {
        TODAY - timedelta(days=i): max(0, (i * 47 % 31 + i // 5) % 13 - 4)
        for i in reversed(range(365))
    }
    return {
        "sample": True,
        "days": days,
        "total": sum(days.values()),
        "commits": 128,
        "prs": 8,
        "issues": 4,
        "stars": 15,
        "repos": 9,
        "followers": 6,
        "contributed": 3,
        "years": 1,
        "languages": Counter(Python=49, JavaScript=22, HTML=14, CSS=9, **{"C#": 6}),
    }


def graph(query, **variables):
    payload = json.dumps(
        {"query": query, "variables": {"login": USER, **variables}}
    ).encode()
    result = json.loads(
        fetch("https://api.github.com/graphql", payload, os.environ["GITHUB_TOKEN"])
    )
    if result.get("errors"):
        raise ValueError(result["errors"][0]["message"])
    return result["data"]["user"]


def github_data():
    if not os.getenv("GITHUB_TOKEN") or OFFLINE:
        return sample()
    try:
        user = graph("""query($login:String!){user(login:$login){createdAt followers{totalCount}
          pullRequests{totalCount} issues{totalCount} repositoriesContributedTo{totalCount}
          contributionsCollection{totalCommitContributions contributionCalendar{
          totalContributions weeks{contributionDays{date contributionCount}}}}}}""")
        cursor = None
        stars = repos = 0
        languages = Counter()
        while True:
            batch = graph(
                """query($login:String!,$cursor:String){user(login:$login){
              repositories(first:50,after:$cursor,ownerAffiliations:OWNER,privacy:PUBLIC){
              pageInfo{endCursor hasNextPage} nodes{name stargazerCount languages(first:100){
              pageInfo{endCursor hasNextPage} edges{size node{name}}}}}}}""",
                cursor=cursor,
            )["repositories"]
            for repo in batch["nodes"]:
                repos += 1
                stars += repo["stargazerCount"]
                page = repo["languages"]
                while True:
                    for edge in page["edges"]:
                        languages[edge["node"]["name"]] += edge["size"]
                    if not page["pageInfo"]["hasNextPage"]:
                        break
                    page = graph(
                        """query($login:String!,$name:String!,$cursor:String!){
                      user(login:$login){repository(name:$name){languages(first:100,after:$cursor){
                      pageInfo{endCursor hasNextPage} edges{size node{name}}}}}}""",
                        name=repo["name"],
                        cursor=page["pageInfo"]["endCursor"],
                    )["repository"]["languages"]
            if not batch["pageInfo"]["hasNextPage"]:
                break
            cursor = batch["pageInfo"]["endCursor"]
        collection = user["contributionsCollection"]
        cal = collection["contributionCalendar"]
        days = {
            date.fromisoformat(d["date"]): d["contributionCount"]
            for week in cal["weeks"]
            for d in week["contributionDays"]
            if d["date"] <= TODAY.isoformat()
        }
        born = date.fromisoformat(user["createdAt"][:10])
        years = (
            TODAY.year - born.year - ((TODAY.month, TODAY.day) < (born.month, born.day))
        )
        return {
            "sample": False,
            "days": days,
            "total": cal["totalContributions"],
            "stars": stars,
            "repos": repos,
            "commits": collection["totalCommitContributions"],
            "followers": user["followers"]["totalCount"],
            "prs": user["pullRequests"]["totalCount"],
            "issues": user["issues"]["totalCount"],
            "contributed": user["repositoriesContributedTo"]["totalCount"],
            "years": years,
            "languages": languages,
        }
    except (OSError, KeyError, ValueError, TypeError) as err:
        print(f"GitHub data unavailable ({err}). Rendering labelled sample statistics.")
        return sample()


def avatar():
    try:
        raw = fetch(f"https://avatars.githubusercontent.com/{USER}?s=256")
    except OSError:
        cached = PROFILE / f"{USER}-avatar.jpg"
        if not cached.is_file():
            return None
        raw = cached.read_bytes()
    try:
        with Image.open(io.BytesIO(raw)) as image:
            return ImageOps.fit(image.convert("RGB"), (224, 224))
    except (OSError, ValueError):
        return None


def image_uri(image):
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=87)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def font_path(weight):
    name = "fragment-mono" if weight == 400 else "bricolage-grotesque"
    return PROFILE / "fonts" / f"{name}-latin-{weight}-normal.woff"


@lru_cache
def widths(weight):
    with TTFont(font_path(weight)) as font:
        metrics = font["hmtx"].metrics
        return {
            cp: metrics[glyph][0] / font["head"].unitsPerEm
            for cp, glyph in font.getBestCmap().items()
        }


def width(value, size, weight):
    return size * sum(widths(weight).get(ord(c), 0.60) for c in str(value))


def text(x, y, value, size=18, color=PAPER, weight=500, anchor="start", maxw=None):
    value = str(value)
    if maxw:
        size = min(size, size * maxw / max(1, width(value, size, weight)))
    return (
        f'<text x="{x}" y="{y}" font-family="{"Fragment" if weight == 400 else "Bricolage"}" '
        f'font-size="{size:.2f}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}" '
        f'textLength="{width(value, size, weight):.2f}" lengthAdjust="spacingAndGlyphs">{esc(value)}</text>'
    )


def lines(value, maxw, size=18, weight=500):
    result = []
    for word in value.split():
        if result and width(result[-1] + " " + word, size, weight) <= maxw:
            result[-1] += " " + word
        else:
            result.append(word)
    return result


def rect(x, y, w, h, fill, rx=0, stroke="none"):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"/>'


def circle(x, y, r, fill, extra=""):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" {extra}/>'


def path(d, fill="none", stroke="none", sw=1):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"/>'


def group(body, attrs=""):
    return f"<g {attrs}>{body}</g>"


def at(x, y, body):
    return group(body, f'transform="translate({x} {y})"')


def rule(x, y, x2, y2):
    return path(f"M{x} {y} L{x2} {y2}", stroke=BORDER)


ALIASES = {
    "Java": "openjdk",
    "C#": "csharp",
    "Node.js": "nodedotjs",
    "VS Code": "visualstudiocode",
    "Email": "gmail",
    "GitHub Actions": "githubactions",
}
SHORT = {
    "Data Structures & Algorithms": "DSA",
    "Object-Oriented Programming": "OOP",
    "AI-Assisted Development": "AI",
    "REST APIs": "API",
    "Open Source": "OSS",
    "Problem Solving": "PS",
    "Animation": "FX",
    "Database systems": "DB",
    "Web technologies": "WEB",
    "Multimodal AI": "AI",
}
BRAND = {
    "python": "#3776AB",
    "c": "#5868A1",
    "openjdk": "#A03E2F",
    "javascript": "#8A6611",
    "html5": "#BF4A28",
    "css3": "#245F9A",
    "sqlite": "#176188",
    "git": "#C64A31",
    "githubactions": "#2467A8",
    "linux": "#725B2B",
    "visualstudiocode": "#1678A8",
    "pytest": "#2D7595",
    "leetcode": "#99651B",
    "postman": "#C4532F",
    "bootstrap": "#69507C",
    "react": "#287489",
    "nodedotjs": "#36703B",
    "mongodb": "#297440",
    "mysql": "#336C86",
    "figma": "#B45237",
    "blender": "#AB591D",
    "linkedin": "#176AAF",
    "gmail": "#AB3933",
    "geeksforgeeks": "#317547",
    "hackerrank": "#21743C",
    "codechef": "#754E36",
}


def logo(label, x, y, size, color=None):
    key = ALIASES.get(label, label.lower())
    if key not in ICONS:
        return text(
            x + size / 2,
            y + size * 0.67,
            SHORT.get(label, label),
            size * 0.44,
            color or INK,
            800,
            "middle",
            size * 1.12,
        )
    return (
        f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24">'
        + path(ICONS[key], color or BRAND.get(key, INK))
        + "</svg>"
    )


def mark(title, subtitle, w=1280):
    return (
        text(36, 51, title, 31, PAPER, 800)
        + text(w - 36, 46, subtitle, 13, MUTE, 400, "end")
        + rule(36, 70, w - 36, 70)
    )


def source(d):
    return "SAMPLE DATA" if d["sample"] else "GITHUB"


def gradient(id, stops, radial=False):
    tag = "radialGradient" if radial else "linearGradient"
    coords = 'cx=".32" cy=".23" r=".83"' if radial else 'x2="1" y2=".35"'
    return (
        f'<{tag} id="{id}" {coords}>'
        + "".join(
            f'<stop offset="{i / (len(stops) - 1):.3f}" stop-color="{col}"/>'
            for i, col in enumerate(stops)
        )
        + f"</{tag}>"
    )


def motion(still, animated):
    if STATIC:
        return still
    return group(still, 'class="still"') + group(animated, 'class="moving"')


def anim(kind, name, values, duration, extra=""):
    return (
        f'<{kind} attributeName="{name}" values="{values}" dur="{duration}s" '
        f'repeatCount="indefinite" {extra}/>'
    )


def card(w, h, title, body, defs="", css="", fill=BG):
    chars = defaultdict(set)
    tree = ET.fromstring("<g>" + defs + body + "</g>")
    for el in tree.iter("text"):
        chars[int(el.get("font-weight"))].update(el.text or "")
    faces = ""
    for weight, letters in sorted(chars.items()):
        with TTFont(font_path(weight), recalcTimestamp=False) as font:
            sub = subset.Subsetter()
            sub.populate(text="".join(sorted(letters)))
            sub.subset(font)
            buf = io.BytesIO()
            font.save(buf)
        encoded = base64.b64encode(buf.getvalue()).decode()
        fam = "Fragment" if weight == 400 else "Bricolage"
        faces += f"@font-face{{font-family:{fam};font-weight:{weight};src:url(data:font/woff;base64,{encoded}) format('woff')}}"
    if STATIC:
        css = ""
    reduce = (
        "*{animation:none!important;transition:none!important}.moving,.transient{display:none!important}"
        ".still{display:inline!important}"
    )
    styles = (
        faces
        + ".still{display:none}"
        + css
        + "@media(prefers-reduced-motion:reduce){"
        + reduce
        + "}"
    )
    if STATIC:
        styles += reduce
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{esc(title, quote=True)}"><title>{esc(title)}</title><style>{styles}</style>'
        f"<defs>{defs}</defs>"
        + rect(1, 1, w - 2, h - 2, fill, 18, BORDER)
        + body
        + "</svg>\n"
    )


def header(data, photo):
    cx, cy = 225, 233
    defs = gradient("warm", [ORANGE, GOLD, GREEN]) + gradient(
        "glass", ["#3E342C", "#1F2221", BG], True
    )
    defs += (
        '<clipPath id="portrait"><circle cx="225" cy="233" r="96"/></clipPath>'
        '<clipPath id="portrait-area"><rect x="12" y="22" width="420" height="415" rx="18"/></clipPath>'
        '<linearGradient id="scan"><stop stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity=".65"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    )
    body = circle(cx, cy, 191, "url(#glass)") + circle(
        cx, cy, 172, "none", 'stroke="#535047" stroke-dasharray="2 8"'
    )
    weeks = defaultdict(int)
    for day, count in data["days"].items():
        weeks[day - timedelta(days=(day.weekday() + 1) % 7)] += count
    values = ([0] * 52 + list(dict(sorted(weeks.items())).values()))[-52:]
    for i, value in enumerate(values):
        level = math.ceil(value / max(1, max(values)) * 5)
        bar = rect(cx - 2, cy - 122 - level * 3.7, 4, 6 + level * 3.7, HEAT[level], 2)
        body += group(bar, f'transform="rotate({i * 360 / 52:.2f} {cx} {cy})"')
    body += circle(
        cx,
        cy,
        105,
        "none",
        'class="ring" stroke="url(#warm)" stroke-width="5" stroke-dasharray="400 8 220 32"',
    )
    if photo:
        uri = image_uri(photo)
        body += f'<image href="{uri}" x="129" y="137" width="192" height="192" clip-path="url(#portrait)" class="photo"/>'
        tiles = ""
        for row in range(24):
            for col in range(24):
                if math.hypot(col - 11.5, row - 11.5) > 12:
                    continue
                i = row * 24 + col
                rgb = photo.getpixel(
                    (int((col + 0.5) * 224 / 24), int((row + 0.5) * 224 / 24))
                )
                tile = rect(
                    129 + col * 8,
                    137 + row * 8,
                    8.25,
                    8.25,
                    "#{:02x}{:02x}{:02x}".format(*rgb),
                    1,
                )
                tiles += group(
                    tile,
                    f'class="tile" style="--dx:{i * 37 % 171 - 85}px;--dy:{i * 19 % 165 - 82}px;--r:{i * 41 % 181 - 90}deg"',
                )
        body += group(tiles, 'class="transient" clip-path="url(#portrait-area)"')
        body += group(
            group(rect(125, 137, 38, 192, "url(#scan)"), 'class="sweep"'),
            'class="transient" clip-path="url(#portrait)"',
        )
    else:
        body += circle(cx, cy, 96, "#282622") + text(
            cx, cy + 23, "CE", 70, GOLD, 800, "middle"
        )
    for i, name in enumerate(
        ["Python", "Flask", "React", "Git", "GitHub", "SQLite", "C#", "Unity"]
    ):
        a = i * math.tau / 8
        x, y = cx + 172 * math.cos(a), cy + 172 * math.sin(a)
        body += group(
            at(
                x,
                y,
                group(
                    circle(0, 0, 17, PAPER) + logo(name, -9, -9, 18), 'class="upright"'
                ),
            ),
            'class="orbit"',
        )
    body += circle(300, 304, 11, GREEN, 'stroke="#151615" stroke-width="4"')
    body += rule(454, 43, 454, 423) + text(491, 68, "~/github $ whoami", 16, GREEN, 400)
    body += text(1232, 67, "@" + USER, 16, MUTE, 400, "end") + text(
        487, 146, CFG["display_name"], 70, PAPER, 800
    )
    body += text(491, 196, CFG["tagline"], 26, GOLD, 500)
    rolecss = ""
    for i, role in enumerate(CFG["roles"]):
        size = 21
        length = width(role, size, 400)
        defs += f'<clipPath id="typing{i}">{rect(490, 213, length + 3, 34, "white")}</clipPath>'
        letter_css = f"steps({len(role)},end)"
        rolecss += (
            f"#typing{i} rect{{transform-origin:490px 0;animation:reveal 14s {letter_css} {-14 + i * 3.5}s infinite}}"
            f".r{i}{{animation:role 14s steps(1,end) {-14 + i * 3.5}s infinite}}"
            f".c{i}{{animation:cursor{i} 14s {letter_css} {-14 + i * 3.5}s infinite}}"
            f"@keyframes cursor{i}{{0%,25%,100%{{transform:translateX(0)}}11%,22%{{transform:translateX({length:.1f}px)}}}}"
        )
        if not STATIC:
            typed = group(
                text(491, 238, role, size, ORANGE, 400), f'clip-path="url(#typing{i})"'
            )
            body += group(
                typed + group(rect(492, 219, 10, 23, ORANGE), f'class="c{i}"'),
                f'class="r{i} moving"',
            )
    still_role = text(491, 238, CFG["roles"][0], 21, ORANGE, 400)
    body += still_role if STATIC else group(still_role, 'class="still"')
    pictos = [
        "M8 17Q0 8 3 5Q7 -1 12 4Q17 8 8 17ZM8 6v2",
        "M0 6l8 -4 8 4 -8 4zM3 9v4q5 4 10 0V9",
        "M0 15l6 -6 4 3 6 -9m-5 0h5v5",
    ]
    for i, label in enumerate(
        [
            CFG["location"],
            CFG["college"] + " · " + CFG["degree"],
            "Learning " + ", ".join(CFG["learning"][:3]),
        ]
    ):
        y = 278 + 29 * i
        body += at(491, y - 14, path(pictos[i], stroke=MUTE, sw=1.5)) + text(
            518, y, label, 17, PAPER, 500, maxw=705
        )
    body += rule(491, 359, 1092, 359) + text(
        1232, 363, source(data), 12, MUTE, 400, "end"
    )
    for i, (key, label) in enumerate(
        [
            ("followers", "followers"),
            ("stars", "stars"),
            ("repos", "public repos"),
            ("total", "yearly contributions"),
        ]
    ):
        x = 491 + i * 181
        body += text(x, 402, f"{data[key]:,}", 32, PAPER, 800) + text(
            x, 427, label, 13, MUTE, 400
        )
    body += text(cx, 446, source(data) + " / 52 WEEKS", 12, MUTE, 400, "middle")
    css = (
        ".ring,.orbit{transform-origin:225px 233px;animation:orbit 36s linear infinite}.ring{animation-duration:16s}"
        ".upright{animation:counter 36s linear infinite}@keyframes counter{to{transform:rotate(-360deg)}}"
        "@keyframes orbit{to{transform:rotate(360deg)}}.photo{animation:photo 14s infinite}"
        "@keyframes photo{0%,9%,97%,100%{opacity:0}23%,81%{opacity:1}}"
        ".tile{transform-box:fill-box;transform-origin:center;animation:tile 14s ease-in-out infinite}"
        "@keyframes tile{0%,100%{opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r))}"
        "10%,85%{opacity:1;transform:none}23%,80%{opacity:0;transform:none}92%{opacity:1}}"
        ".sweep{animation:sweep 14s infinite}@keyframes sweep{0%,32%,100%{opacity:0;transform:translateX(-40px)}"
        "36%{opacity:.42}44%,99%{opacity:0;transform:translateX(230px)}}"
        "@keyframes reveal{0%,25%,100%{transform:scaleX(0)}11%,22%{transform:scaleX(1)}}"
        "@keyframes role{0%,24%{opacity:1}25%,100%{opacity:0}}"
    ) + rolecss
    return card(1280, 468, CFG["name"] + " · " + CFG["tagline"], body, defs, css)


def about(photo):
    body = mark("About me", "MESSAGES")
    body += circle(58, 110, 20, "#35332E")
    defs = '<clipPath id="mini"><circle cx="58" cy="110" r="19"/></clipPath>'
    if photo:
        body += f'<image href="{image_uri(photo)}" x="39" y="91" width="38" height="38" clip-path="url(#mini)"/>'
    else:
        body += text(58, 116, "CE", 16, GOLD, 800, "middle")
    body += (
        circle(73, 124, 5, GREEN)
        + text(91, 108, CFG["name"], 20, PAPER, 700)
        + text(91, 130, "online · usually replies in a commit", 13, GREEN, 400)
    )
    messages = [
        "What are you studying?",
        CFG["degree"] + " at " + CFG["college"] + ".",
        "What are you learning?",
        "Python, Flask, HTML, CSS, JavaScript and data structures & algorithms.",
        "How do you practice?",
        "I solve DSA problems on LeetCode and sync my solutions with LeetHub.",
        "What else are you exploring?",
        "Git, GitHub and open source development. I learn by building projects.",
    ]
    css = "@keyframes bounce{50%{transform:translateY(-4px)}}.dot{animation:bounce .6s infinite alternate}"
    for i, msg in enumerate(messages):
        w = width(msg, 18, 500) + 37
        y = 153 + i * 43
        x = 1244 - w if i % 2 else 38
        bubble = rect(x, y, w, 37, ORANGE if i % 2 else "#282B2D", 15) + text(
            x + 18, y + 25, msg, 18, INK if i % 2 else PAPER
        )
        body += group(bubble, f'class="msg{i}"')
        dots = "".join(
            group(
                circle(x + 19 + j * 10, y + 20, 3, MUTE),
                f'class="dot" style="animation-delay:{j * 0.12}s"',
            )
            for j in range(3)
        )
        body += group(
            rect(x, y, 59, 37, "#282B2D", 15) + dots, f'class="typing{i} transient"'
        )
        start, end = i * 9, i * 9 + 5
        css += (
            f".msg{i}{{animation:msg{i} 22s infinite}}.typing{i}{{animation:typing{i} 22s steps(1,end) infinite}}"
            f"@keyframes msg{i}{{0%,{end}%{{opacity:0}}{end + 1}%,97%{{opacity:1}}100%{{opacity:0}}}}"
            f"@keyframes typing{i}{{{'' if start == 0 else '0%{opacity:0}'}{start}%{{opacity:1}}{end}%,100%{{opacity:0}}}}"
        )
    return card(1280, 512, "About " + CFG["name"], body, defs, css)


def tech():
    body = mark("Tech stack", "TOOLS, SKILLS & PROJECT TECHNOLOGIES")
    defs = gradient("pearl", ["#FFFFFF", "#F8F1E2", "#DAD1C3", "#B7AD9E"], True)
    defs += '<filter id="shadow" x="-.4" y="-.4" width="1.8" height="2"><feDropShadow dx="0" dy="3" stdDeviation="2" flood-opacity=".5"/></filter>'
    for index, (label, names) in enumerate(CFG["stack"].items()):
        cx, cy = 216 + index * 424, 197
        if index:
            body += rule(cx - 212, 91, cx - 212, 484)
        body += text(cx, 108, label, 18, ACCENTS[index], 400, "middle")
        layers = ["", ""]
        base_layers = ["", ""]
        for i, name in enumerate(names):
            symbol = f"tool{index}_{i}"
            defs += (
                f'<g id="{symbol}">'
                + circle(
                    0, 0, 18, "url(#pearl)", 'stroke="#BDAD99" filter="url(#shadow)"'
                )
                + logo(name, -10, -10, 20)
                + '<ellipse cx="-6" cy="-11" rx="5" ry="2" fill="white" opacity=".7"/></g>'
            )
            direction = (-1) ** index
            angles = [
                math.tau * (i / len(names) + direction * j / 48) for j in range(49)
            ]
            points = [
                (cx + 160 * math.cos(a), cy + 37 * math.sin(a) - 17 * math.cos(a))
                for a in angles
            ]
            scales = [0.78 + 0.24 * math.sin(a) for a in angles]
            opacity = [0.78 + 0.22 * math.sin(a) for a in angles]
            use = f'<use href="#{symbol}"/>'
            base = at(*points[0], group(use, f'transform="scale({scales[0]})"'))
            base_layers[int(math.sin(angles[0]) >= 0)] += base
            for front in (0, 1):
                visible = ";".join(
                    "visible" if int(math.sin(a) >= 0) == front else "hidden"
                    for a in angles
                )
                show = anim("animate", "visibility", visible, 24, 'calcMode="discrete"')
                travel = anim(
                    "animateTransform",
                    "transform",
                    ";".join(f"{x:.1f} {y:.1f}" for x, y in points),
                    24,
                    'type="translate"',
                )
                scale = anim(
                    "animateTransform",
                    "transform",
                    ";".join(f"{v:.3f}" for v in scales),
                    24,
                    'type="scale"',
                )
                glow = anim(
                    "animate", "opacity", ";".join(f"{v:.3f}" for v in opacity), 24
                )
                layers[front] += group(travel + show + group(scale + glow + use))
        rail = f'<ellipse cx="{cx}" cy="{cy}" rx="162" ry="37" transform="rotate(-6 {cx} {cy})" fill="none" stroke="#514C44"/>'
        hub = circle(cx, cy, 29, "#232424", 'stroke="#514C44"') + logo(
            ["Flask", "Git", "Unity"][index], cx - 13, cy - 13, 26, ACCENTS[index]
        )
        body += (
            rail
            + motion(base_layers[0], layers[0])
            + hub
            + motion(base_layers[1], layers[1])
        )
        for i, name in enumerate(names):
            x, y = cx - 187 + (i // 6) * 192, 293 + (i % 6) * 34
            body += logo(name, x, y - 13, 17, ACCENTS[index]) + text(
                x + 24, y, name, 16, PAPER, 500, maxw=158
            )
    return card(1280, 500, "Tech stack", body, defs)


def stats(d):
    body = mark("GitHub stats", source(d), 630)
    defs = gradient("coin", ["#BA813B", "#FFE39C", GOLD, "#B37831"])
    floor = 249
    keys = ["commits", "prs", "issues", "stars", "followers", "repos"]
    labels = ["Commits¹", "PRs", "Issues", "Stars", "Followers", "Repos"]
    maximum = max(1, *[d[key] for key in keys])
    for i, (key, label) in enumerate(zip(keys, labels)):
        x = 31 + i * 68
        h = 3 + 95 * math.log1p(d[key]) / math.log1p(maximum)
        y = floor - h
        body += path(f"M{x - 5} {floor + 3}l15 -9h42l-15 9z", "#343331")
        bar = (
            rect(x, y, 34, h, ORANGE)
            + path(f"M{x + 34} {y}l9 -6v{h}l-9 6z", "#A8592A")
            + path(f"M{x} {y}l9 -6h34l-9 6z", GOLD)
        )
        body += group(
            bar,
            f'class="bar" style="transform-origin:{x}px {floor}px;animation-delay:{i * 0.09}s"',
        )
        body += group(
            text(x + 21, y - 14, f"{d[key]:,}", 19, PAPER, 700, "middle", 64),
            'class="value"',
        )
        body += text(x + 20, 275, label, 12, MUTE, 400, "middle")
    score = sum(d[key] * factor for key, factor in zip(keys, [1, 5, 2, 10, 2, 5]))
    rank = next(
        (
            letter
            for threshold, letter in [
                (1000, "S"),
                (500, "A+"),
                (250, "A"),
                (100, "A-"),
                (50, "B+"),
            ]
            if score >= threshold
        ),
        "B",
    )
    body += rule(450, 100, 450, 285) + text(
        530, 122, "PROFILE RANK", 12, MUTE, 400, "middle"
    )
    coin = (
        circle(4, 1, 42, "#A67535")
        + circle(0, 0, 41, "url(#coin)")
        + circle(0, 0, 33, "none", 'stroke="#996527"')
        + text(0, 13, rank, 39, "#4B3015", 800, "middle")
    )
    body += at(530, 193, group(coin, 'class="flip"')) + text(
        529, 268, "Activity score", 14, MUTE, 500, "middle"
    )
    body += text(33, 316, "¹ Past year", 12, MUTE, 400) + text(
        599,
        316,
        f"{d['contributed']:,} repositories contributed to",
        12,
        MUTE,
        400,
        "end",
    )
    css = (
        ".bar{animation:grow .9s both}.value{animation:pop 1.2s both}@keyframes grow{from{transform:scaleY(.01)}}"
        "@keyframes pop{0%,50%{opacity:0;transform:translateY(6px)}}.flip{animation:flip 6s ease-in-out infinite}"
        "@keyframes flip{0%,65%,100%{transform:scaleX(1)}80%{transform:scaleX(.1)}}"
    )
    return card(630, 340, "GitHub stats", body, defs, css)


def languages(d):
    body = mark("Most used languages", source(d), 630)
    values = d["languages"].most_common()
    if not values:
        return card(
            630,
            340,
            "Most used languages",
            body + text(36, 182, "No public language bytes reported.", 20, MUTE),
        )
    items = (
        values
        if len(values) <= 6
        else values[:5] + [("Other", sum(n for _, n in values[5:]))]
    )
    total = sum(n for _, n in items)
    cols = SOLIDS + ["#C7A680", "#9DA7A5"]
    angle = -math.pi / 2

    def point(a, inner=False, depth=0):
        r = 0.52 if inner else 1
        return f"{160 + 106 * r * math.cos(a):.2f},{202 + 69 * r * math.sin(a) + depth:.2f}"

    walls, tops = [], []
    for i, (name, n) in enumerate(items):
        end = angle + math.tau * n / total
        # Split full circles into two arcs so a one-language repository has a complete ring.
        mid = (angle + end) / 2
        arc = f"M{point(angle)} A106 69 0 0 1 {point(mid)} A106 69 0 0 1 {point(end)}"
        top = (
            arc
            + f" L{point(end, True)} A55.12 35.88 0 0 0 {point(mid, True)} A55.12 35.88 0 0 0 {point(angle, True)} Z"
        )
        a, b = max(angle, 0), min(end, math.pi)
        wall = ""
        if a < b:
            wall = path(
                f"M{point(a)} A106 69 0 0 1 {point(b)} L{point(b, depth=17)} A106 69 0 0 0 {point(a, depth=17)} Z",
                cols[i],
            )
            wall += group(wall, 'style="filter:brightness(0)" opacity=".25"')
        attrs = f'class="slice s{i}" style="--delay:{i * 0.08}s"'
        walls.append(group(wall, attrs))
        tops.append(group(path(top, cols[i], BG, 2), attrs))
        y = 110 + i * 34
        body += (
            rect(306, y - 11, 11, 11, cols[i], 3)
            + text(327, y, name, 18, PAPER, 700, maxw=168)
            + text(594, y, f"{n / total:.1%}", 15, MUTE, 400, "end")
        )
        angle = end
    body += "".join(walls + tops) + text(
        36, 316, "Public repository language bytes", 12, MUTE, 400
    )
    css = (
        ".slice{animation:land .8s var(--delay) both}.s0{animation:land .8s both,lift 7s 1s infinite}"
        "@keyframes land{from{transform:translateY(-18px);opacity:0}}"
        "@keyframes lift{0%,55%,100%{transform:none}70%,83%{transform:translateY(-7px)}}"
    )
    return card(630, 340, "Most used languages", body, css=css)


def streak(d):
    body = mark("Contribution streaks", source(d) + " / PAST YEAR")
    days = d["days"]
    runs = []
    for day, count in sorted(days.items()):
        if count:
            if runs and runs[-1][-1] + timedelta(days=1) == day:
                runs[-1].append(day)
            else:
                runs.append([day])
    best = max(runs, key=len, default=[])
    current = runs[-1] if runs and runs[-1][-1] >= TODAY - timedelta(days=1) else []

    def span(run):
        return f"{run[0]:%d %b %Y} – {run[-1]:%d %b %Y}" if run else "No active days"

    for i, (label, val, dates) in enumerate(
        [
            ("Total contributions", d["total"], span(sorted(days))),
            ("Current streak", len(current), span(current)),
            ("Longest streak", len(best), span(best)),
        ]
    ):
        x = 44 + i * 420
        if i:
            body += rule(x - 20, 90, x - 20, 217)
        body += text(x, 112, label, 18, MUTE, 500) + text(
            x, 175, f"{val:,}", 53, ACCENTS[i], 800
        )
        body += text(x, 211, dates, 14, PAPER, 400)
    flame = path(
        "M0 18C-16 10 -15 0 -5 -12Q-5 -3 1 -4Q7 -12 4 -22C25 -5 21 11 7 18Z", ORANGE
    )
    body += at(
        793,
        153,
        circle(0, 0, 33, "none", 'stroke="#35332E" stroke-width="5"')
        + circle(
            0,
            0,
            33,
            "none",
            f'stroke="{GOLD}" stroke-width="5" stroke-dasharray="{min(1, len(current) / max(1, len(best))) * 207:.1f} 208" transform="rotate(-90)"',
        )
        + group(flame, 'class="flame"'),
    )
    return card(
        1280,
        245,
        "Contribution streaks",
        body,
        css=".flame{animation:flick 1.1s ease-in-out infinite alternate}@keyframes flick{to{transform:scale(.91,1.1)}}",
    )


def tetris(d):
    body = mark("Contribution Tetris", source(d) + " / CONTRIBUTION CALENDAR")
    step, cell, x0, y0 = 21, 16, 96, 163
    latest = max(d["days"], default=TODAY)
    start = latest - timedelta(days=(latest.weekday() + 1) % 7 + 52 * 7)
    seen_month = None
    cells = mask = css = ""
    best = max(d["days"], key=d["days"].get, default=None)
    maxc = max(d["days"].values(), default=0)
    for c in range(53):
        startpc = 2 + c * 1.06
        css += (
            f".drop{c}{{animation:drop{c} 16s linear infinite}}@keyframes drop{c}{{"
            f"0%,{startpc:.2f}%{{transform:translateY(-36px) scale(.3);opacity:0}}"
            f"{startpc + 2.3:.2f}%{{transform:translateY(3px);opacity:1}}"
            f"{startpc + 3.5:.2f}%,87%{{transform:none;opacity:1}}91%{{transform:scale(1.16);opacity:1}}"
            "95%,100%{transform:scale(.08);opacity:0}}"
        )
        x = x0 + c * step
        for r in range(7):
            day = start + timedelta(days=c * 7 + r)
            if day not in d["days"]:
                continue
            v = d["days"][day]
            y = y0 + r * 21
            level = math.ceil(5 * math.sqrt(v / max(1, maxc)))
            if day.month != seen_month:
                if c < 52 and (c > 2 or seen_month is None):
                    body += text(x, 150, calendar.month_abbr[day.month], 12, MUTE, 400)
                seen_month = day.month
            edge = PAPER if day == latest else "none"
            tile = rect(x, y, cell, cell, HEAT[level], 3, edge)
            if day == latest:
                tile = group(tile, 'class="today"')
            cells += group(
                f"<title>{day} · {v} contributions</title>" + tile,
                f'class="drop{c} block"',
            )
            mask += rect(x, y, cell, cell, "white", 3)
    body += cells
    for r, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        body += text(73, y0 + 12 + r * 21, label, 13, MUTE, 400, "end")
    defs = (
        '<mask id="tiles">'
        + mask
        + "</mask>"
        + gradient("gleam", ["#777", "#FFF", "#777"])
    )
    body += group(
        group(rect(x0 - 70, y0, 60, 149, "url(#gleam)"), 'class="light"'),
        'class="transient" mask="url(#tiles)"',
    )
    body += rect(x0 - 2, 92, 1115, 5, "#554E3D", 2) + rect(x0 - 2, 93, 1115, 1, GOLD)
    trolley = (
        rect(-12, -11, 29, 13, GOLD, 4)
        + circle(-6, 3, 3, INK)
        + circle(10, 3, 3, INK)
        + path("M2 3V18m-7 0 3 6h8l3 -6", stroke=GOLD, sw=2)
        + rect(-3, 19, 10, 9, GREEN, 2)
    )
    body += at(x0 + 6, 94, group(trolley, 'class="crane"'))
    css += (
        ".block{transform-box:fill-box;transform-origin:center}.crane{animation:ride 16s infinite linear}"
        "@keyframes ride{0%,2%{transform:none}57.12%,82%{transform:translateX(1092px)}98%,100%{transform:none}}"
        ".light{opacity:0;animation:light 16s linear infinite}@keyframes light{62%{opacity:0;transform:none}"
        "64%{opacity:.18}79%{opacity:.18;transform:translateX(1200px)}80%,100%{opacity:0}}"
        ".today{animation:today 2s infinite alternate}@keyframes today{to{stroke-width:3}}"
    )
    if best:
        body += rect(96, 328, 345, 32, "#262925", 8) + text(
            110, 349, f"Peak · {best:%d %b %Y} · {maxc} contributions", 13, GREEN, 400
        )
    body += text(976, 348, "Less", 12, MUTE, 400, "end")
    for i, col in enumerate(HEAT):
        body += rect(989 + i * 23, 335, 16, 16, col, 3)
    body += text(1138, 348, "More", 12, MUTE, 400)
    return card(1280, 383, "Contribution Tetris", body, defs, css)


def activity(d):
    body = mark("Contribution activity", source(d) + " / LAST 60 DAYS")
    last = max(d["days"], default=TODAY)
    dates = [last - timedelta(days=59 - i) for i in range(60)]
    vals = [d["days"].get(k, 0) for k in dates]
    peak = max(vals)
    pts = [(63 + i * 19.15, 259 - 132 * v / max(1, peak)) for i, v in enumerate(vals)]
    for i in range(0, 60, 3):
        x = pts[i][0]
        body += path(f"M{x} 265l29 -20", stroke=BORDER)
    for i in range(4):
        body += rule(63 + i * 8, 265 - i * 5, 1193 + i * 8, 265 - i * 5)
    ridge = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts)
    face = path(ridge + f" L{pts[-1][0]:.2f} 260H63Z", "url(#face)")
    for i, ((x, y), (xx, yy)) in enumerate(itertools.pairwise(pts)):
        fraction = (vals[i] + vals[i + 1]) / (2 * max(1, peak))
        color = f"rgb(255,{round(212 - 74 * fraction)},{round(92 - 31 * fraction)})"
        face += path(f"M{x} {y}l13 -9L{xx + 13} {yy - 9}l-13 9Z", color, color, 0.5)
    dot = circle(0, 0, 5, PAPER)
    rider = '<animateMotion dur="10s" repeatCount="indefinite" path="' + ridge + '"/>'
    body += group(face + motion(at(*pts[-1], dot), group(rider + dot)), 'class="rise"')
    p = vals.index(peak)
    px, py = pts[p]
    tx = min(1128, max(56, px - 50))
    body += rect(tx, py - 43, 102, 25, "#312C20", 8) + text(
        tx + 51, py - 26, f"Peak · {peak}", 12, GOLD, 400, "middle"
    )
    for i in [0, 15, 30, 45, 59]:
        body += text(
            pts[i][0], 293, dates[i].strftime("%d %b"), 13, MUTE, 400, "middle"
        )
    return card(
        1280,
        317,
        "Contribution activity",
        body,
        gradient("face", ["#9C532C", ORANGE, "#644529"]),
        ".rise{transform-origin:0 260px;animation:rise 1.1s both}@keyframes rise{from{transform:scaleY(.015)}}",
    )


def trophies(d):
    body = mark("Trophy cabinet", source(d) + " / PROFILE MILESTONES")
    defs = (
        '<linearGradient id="spot" x2="0" y2="1"><stop stop-color="#FBE2AC" stop-opacity=".15"/>'
        '<stop offset="1" stop-color="#FBE2AC" stop-opacity="0"/></linearGradient>'
    )
    metals = [
        ("Bronze", "#CE9470", "#714731", "#F8CFAC"),
        ("Silver", "#BDBFBA", "#646765", "#F3F3E8"),
        ("Gold", GOLD, "#87602E", "#FFF0B6"),
    ]
    for name, col, shade, light in metals:
        defs += gradient(name, [shade, col, light, col, shade])
    goals = [
        ("Commits", "commits", 100, 500),
        ("Stars", "stars", 10, 50),
        ("Pull requests", "prs", 10, 50),
        ("Repositories", "repos", 5, 25),
        ("Followers", "followers", 10, 50),
        ("Issues", "issues", 10, 50),
        ("Years", "years", 1, 3),
    ]
    for i, (label, key, silver, gold) in enumerate(goals):
        x = 106 + i * 178
        v = d[key]
        rank = int(v >= silver) + int(v >= gold)
        name, col, shade, light = metals[rank]
        body += at(x, 91, path("M-6 0h12l55 139H-61Z", "url(#spot)"))
        body += at(
            x,
            228,
            path("M-43 0l13 -8h67l11 8 -12 10h-66z", "#4A4945")
            + path("M-43 0l13 8h66l12 -8v8l-12 9h-66l-13 -9z", "#302F2C"),
        )
        cup = (
            path("M-24 -40h-12q-3 24 18 26m42 -26h12q3 24 -18 26", stroke=col, sw=5)
            + path(
                "M-24 -47h48q0 37 -20 42v15h10l4 5h-36l4 -5h10V-5q-20 -5 -20 -42z",
                f"url(#{name})",
            )
            + '<ellipse cx="0" cy="-47" rx="24" ry="4" fill="'
            + light
            + '"/>'
            + text(0, -24, ["III", "II", "I"][rank], 12, shade, 800, "middle")
        )
        body += at(
            x, 200, group(cup, f'class="turn" style="animation-delay:{-i * 0.6}s"')
        )
        body += (
            text(x, 267, name, 12, col, 400, "middle")
            + text(x, 299, f"{v:,}", 27, PAPER, 800, "middle")
            + text(x, 322, label, 15, MUTE, 500, "middle")
        )
        goal = silver if rank == 0 else gold
        body += rect(x - 54, 337, 108, 4, BORDER, 2) + rect(
            x - 54, 337, 108 * min(1, v / goal), 4, col, 2
        )
    return card(
        1280,
        365,
        "Trophy cabinet",
        body,
        defs,
        ".turn{animation:turn 5s ease-in-out infinite alternate}@keyframes turn{to{transform:translate(3px,-5px) skewY(-3deg)}}",
    )


def read_badges():
    from html.parser import HTMLParser
    from urllib.parse import parse_qs, urlparse

    class Badges(HTMLParser):
        def __init__(self):
            super().__init__()
            self.items = {}
            self.active = None

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "a":
                url = urlparse(attrs.get("href") or "")
                self.active = parse_qs(url.query).get("achievement", [None])[0]
                if self.active:
                    self.items.setdefault(self.active, 1)
            if tag == "img":
                slug = re.search(r"/achievements/([\w-]+)/", attrs.get("src") or "")
                if slug:
                    self.items.setdefault(slug[1], 1)
            for key in ("aria-label", "title", "alt"):
                self.read_tier(attrs.get(key) or "")

        def handle_endtag(self, tag):
            if tag == "a":
                self.active = None

        def read_tier(self, value):
            tier = re.search(r"[x×]\s*(\d+)", value, re.IGNORECASE)
            if self.active and tier:
                self.items[self.active] = max(self.items[self.active], int(tier[1]))

        def handle_data(self, data):
            self.read_tier(data)

    for suffix in ["?tab=achievements", ""]:
        try:
            parser = Badges()
            parser.feed(fetch("https://github.com/" + USER + suffix).decode())
            if parser.items:
                return list(parser.items.items()), False
        except (OSError, ValueError):
            continue
    return [
        ("pull-shark", 2),
        ("quickdraw", 1),
        ("pair-extraordinaire", 3),
        ("galaxy-brain", 1),
    ], True


GLYPHS = {
    "pull-shark": "M-18 10Q-7 6 -4 -12L9 -20Q6 -3 18 10Q12 16 6 11Q0 16 -6 11Q-12 16 -18 10Z",
    "quickdraw": "M5 -21l-19 25h12l-4 17L17 -8H5Z",
    "pair-extraordinaire": "M-21 0l12 -14 12 14 -12 14zM-3 0l12 -14 12 14 -12 14z",
    "galaxy-brain": "M0 -17C25 -17 25 17 0 17C-25 17 -25 -17 0 -17ZM-20 16L20 -16M-11 18L20 -7",
    "starstruck": "M0 -20l6 13 15 2 -11 10 3 15 -13 -7 -13 7 3 -15 -11 -10 15 -2z",
    "yolo": "M-18 2l12 12 25 -29",
    "public-sponsor": "M0 18L-17 1Q-23 -16 -9 -16Q-4 -16 0 -10Q5 -20 14 -15Q27 -8 14 5Z",
}


def achievements():
    badges, examples = read_badges()
    body = mark(
        "GitHub achievements", "SAMPLE BADGES" if examples else "GITHUB PROFILE"
    )
    css = (
        ".badge{animation:badge 12s ease-in-out infinite}@keyframes badge{0%{transform:scaleX(.05) rotate(-20deg)}"
        "7%,74%,89%,100%{transform:none}81%{transform:scaleX(.1)}}"
    )
    ncol = min(7, len(badges))
    nrow = math.ceil(len(badges) / ncol)
    for i, (slug, tier) in enumerate(badges):
        x, y = 40 + (i % ncol + 0.5) * 1200 / ncol, 152 + (i // ncol) * 128
        col = SOLIDS[i % 4]
        hexagon = path("M0 -45l39 23v44L0 45l-39 -23v-44Z", "#252624", col, 2)
        hexagon += path("M0 -38l33 19v38L0 38l-33 -19v-38Z", "none", "#48463F")
        hexagon += path(
            GLYPHS.get(slug, "M0 -16l16 16 -16 16 -16 -16z"), "none", col, 3
        )
        body += at(
            x, y, group(hexagon, f'class="badge" style="animation-delay:{-i * 2}s"')
        )
        if tier > 1:
            body += rect(x + 21, y - 42, 32, 20, col, 9) + text(
                x + 37, y - 28, "×" + str(tier), 11, INK, 700, "middle"
            )
        name = {"yolo": "YOLO"}.get(slug, slug.replace("-", " ").title())
        body += text(x, y + 70, name, 19, PAPER, 700, "middle", 1200 / ncol - 16)
    footer = (
        "Sample display · Public achievement data unavailable."
        if examples
        else "Badges and tiers from the public GitHub profile."
    )
    body += text(36, 254 + (nrow - 1) * 128, footer, 13, MUTE, 400)
    return card(1280, 277 + (nrow - 1) * 128, "GitHub achievements", body, css=css)


def platforms():
    body = mark("Competitive programming", "PRACTICE & EXPLORATION")
    defs = '<linearGradient id="shine"><stop stop-color="white" stop-opacity="0"/><stop offset=".5" stop-color="white" stop-opacity=".38"/><stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>'
    for i, (name, (status, caption)) in enumerate(CFG["platforms"].items()):
        x = 35 + i * 306
        col = SOLIDS[i]
        defs += (
            f'<clipPath id="p{i}">' + rect(0, 0, 290, 157, "white", 14) + "</clipPath>"
        )
        tile = rect(0, 0, 290, 157, col, 14) + group(
            logo(name, 202, -10, 105, INK), 'opacity=".12"'
        )
        tile += text(18, 38, name, 25, INK, 800) + text(18, 84, status, 21, INK, 700)
        tile += text(18, 112, caption, 15, INK, 500, maxw=254)
        tile += rect(18, 128, 250, 4, "#292521", 2)
        # Segments indicate the stated practice stage, independent of platform counts.
        tile += rect(18, 128, 84 if status == "Practicing" else 4, 4, PAPER, 2)
        tile += group(rect(-55, 0, 42, 160, "url(#shine)"), 'class="shine transient"')
        body += at(
            x,
            95,
            group(
                group(tile, f'clip-path="url(#p{i})"'),
                f'class="float" style="animation-delay:{-i * 0.7}s"',
            ),
        )
    body += text(36, 285, "LeetCode Solutions", 17, PAPER, 700) + text(
        208,
        285,
        "Python, C and Java · Data structures, algorithms and problem solving.",
        15,
        MUTE,
    )
    css = (
        ".float{animation:float 5s ease-in-out infinite alternate}@keyframes float{to{transform:translateY(-3px)}}"
        ".shine{animation:shine 7s infinite}@keyframes shine{0%,58%{transform:none}85%,100%{transform:translateX(370px)}}"
    )
    return card(
        1280, 310, "Competitive programming and LeetCode Solutions", body, defs, css
    )


def project(p, index):
    col = SOLIDS[index]
    body = text(33, 53, p["name"], 38, INK, 800, maxw=392)
    chip = width(p["status"], 13, 400) + 30
    body += rect(600 - chip, 25, chip, 30, INK, 15) + text(
        600 - chip / 2, 45, p["status"], 13, col, 400, "middle"
    )
    for i, line in enumerate(lines(p["description"], 555, 21, 500)):
        body += text(34, 106 + i * 27, line, 21, INK)
    body += path("M33 175h564", stroke=INK, sw=0.65)
    pillw = width(p["language"], 14, 700) + 30
    body += rect(33, 197, pillw, 29, INK, 14) + text(
        48, 217, p["language"], 14, col, 700
    )
    x = 40 + pillw
    for label in p["tech"]:
        lw = 17 if ALIASES.get(label, label.lower()) in ICONS else 0
        w = width(label, 14, 500) + lw + 12
        body += rect(x, 197, w, 29, "none", 13, INK)
        if lw:
            body += logo(label, x + 6, 205, 13, INK)
        body += text(x + 6 + lw, 217, label, 14, INK)
        x += w + 5
    return card(630, 252, p["name"] + " · " + p["description"], body, fill=col)


def button(name):
    body = logo(name, 12, 17, 20, PAPER) + text(41, 33, name, 15, PAPER, 700, maxw=123)
    body += group(rect(12, 47, 150, 2, ORANGE, 1), 'class="line"')
    return card(
        178,
        56,
        name,
        body,
        css=".line{animation:glow 4s ease-in-out infinite alternate}@keyframes glow{from{opacity:.3;transform:scaleX(.5)}to{opacity:.95}}",
    )


def footer():
    msg = "Thanks for stopping by — let's build something that scales."
    length = width(msg, 21, 400)
    x = (1280 - length) / 2
    defs = '<clipPath id="line">' + rect(x, 15, length + 2, 48, "white") + "</clipPath>"
    body = group(text(x, 49, msg, 21, GOLD, 400), 'clip-path="url(#line)"')
    css = f"#line rect{{transform-origin:{x}px 0;animation:type 10s steps({len(msg)},end) infinite}}@keyframes type{{0%{{transform:scaleX(0)}}55%,100%{{transform:scaleX(1)}}}}"
    return card(1280, 77, msg, body, defs, css)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def build():
    d = github_data()
    photo = avatar()
    files = {}
    rows = []

    def add(filename, svg, alt, width="100%", url=None):
        files[filename] = svg
        tag = f'<img src="profile/cards/{filename}" width="{width}" alt="{esc(alt, quote=True)}" />'
        return f'<a href="{esc(url, quote=True)}">{tag}</a>' if url else tag

    rows.append(
        add(
            "01-header.svg",
            header(d, photo),
            CFG["name"] + " (@" + USER + ") · " + CFG["tagline"],
        )
    )
    rows.append(
        f'<img src="https://komarev.com/ghpvc/?username={USER}&amp;color=FF8A3D&amp;style=flat-square" alt="Profile views" />'
    )
    rows.append(
        add(
            "02-about.svg",
            about(photo),
            "About Christiv · " + CFG["degree"] + " at " + CFG["college"],
        )
    )
    rows.append(
        add(
            "03-tech-stack.svg",
            tech(),
            "Tech stack · "
            + ", ".join(v for names in CFG["stack"].values() for v in names),
        )
    )
    rows.append(
        " ".join(
            [
                add("04-github-stats.svg", stats(d), "GitHub stats", "49%"),
                add(
                    "05-languages.svg",
                    languages(d),
                    "Most used languages by repository bytes",
                    "49%",
                ),
            ]
        )
    )
    for filename, svg, alt in [
        ("06-streak", streak(d), "Contribution streaks"),
        ("07-contribution-tetris", tetris(d), "Contribution Tetris calendar"),
        ("08-activity", activity(d), "Contribution activity over the past 60 days"),
        ("09-trophies", trophies(d), "Trophy cabinet"),
        ("10-achievements", achievements(), "GitHub achievements"),
        (
            "11-coding-platforms",
            platforms(),
            "LeetCode Solutions synced with LeetHub. CodeChef, GeeksforGeeks and HackerRank planned.",
        ),
    ]:
        rows.append(add(filename + ".svg", svg, alt))
    project_tags = []
    for i, p in enumerate(CFG["projects"]):
        link = p.get("url") or "#" + slug(p["name"])
        project_tags.append(
            add(
                "12-" + slug(p["name"]) + ".svg",
                project(p, i),
                p["name"] + " · " + p["description"],
                "49%",
                link,
            )
        )
    rows.extend(
        [" ".join(project_tags[i : i + 2]) for i in range(0, len(project_tags), 2)]
    )
    buttons = []
    for name, url in CFG["links"].items():
        alt = (
            name + " platform homepage"
            if name in ("CodeChef", "GeeksforGeeks")
            else name
        )
        buttons.append(
            add("13-" + slug(name) + ".svg", button(name), alt, "13.4%", url)
        )
    rows.append(" ".join(buttons))
    rows.append(
        add(
            "14-footer.svg",
            footer(),
            "Thanks for stopping by — let's build something that scales.",
        )
    )
    notes = ["<details>", "<summary>Project notes</summary>", ""]
    for p in CFG["projects"]:
        technologies = ", ".join([p["language"]] + p["tech"])
        notes.extend(
            [
                "### " + p["name"],
                "",
                p.get("note", p["description"]),
                "",
                technologies + ".",
                "",
            ]
        )
    notes.append("</details>")
    readme = (
        "\n\n".join('<p align="center">\n  ' + row + "\n</p>" for row in rows)
        + "\n\n"
        + "\n".join(notes)
        + "\n"
    )
    CARDS.mkdir(exist_ok=True)
    for filename, svg in files.items():
        ET.fromstring(svg)
        (CARDS / filename).write_text(svg, encoding="utf8", newline="\n")
    (ROOT / "README.md").write_text(readme, encoding="utf8", newline="\n")
    print(
        f"Rendered {len(files)} cards · stats={source(d)} · static={STATIC} · avatar={'photo' if photo else 'initials'}"
    )


if __name__ == "__main__":
    build()
