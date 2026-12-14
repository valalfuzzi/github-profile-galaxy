#!/usr/bin/env python3
"""Builds a GitHub profile README from live GitHub data.

Reads profile.json (your settings) and README.template.md, asks the GitHub
API for your public repositories, and writes assets/*.svg and README.md.
Standard library only. Token: $GITHUB_TOKEN, or `gh auth token` locally.

    python3 scripts/build.py                     # live data
    python3 scripts/build.py --data saved.json   # a saved API response, no network
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
FALLBACK_COLOR = "#8b8cff"

DEFAULTS = {
    "username": "",
    "name": "Your Name",
    "tagline": "One line about you",
    "max_projects": 6,
    "sections": {"projects": "Brightest stars", "stack": "Elements", "links": "Transmission"},
    "colors": {
        "accent": "#8b8cff",
        "accent_light": "#a5b4fc",
        "sky": ["#0d1230", "#070a18"],
        "glows": ["#6d5dfc", "#b14fd8", "#1fb6a6", "#e0566b"],
    },
    "links": [],
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, privacy: PUBLIC, isFork: false,
                 ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name description stargazerCount pushedAt url
        repositoryTopics(first: 3) { nodes { topic { name } } }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


# ---------------------------------------------------------------- config

def load_config(path: Path) -> dict:
    """profile.json merged over the defaults, so a missing key never crashes."""
    raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    cfg = {**DEFAULTS, **{k: v for k, v in raw.items() if not k.startswith("_")}}
    cfg["sections"] = {**DEFAULTS["sections"], **raw.get("sections", {})}
    cfg["colors"] = {**DEFAULTS["colors"], **raw.get("colors", {})}
    return cfg


def resolve_username(cfg: dict, env: dict | None = None) -> str:
    """$PROFILE_USERNAME, then profile.json, then the repo owner, then `gh`."""
    env = os.environ if env is None else env
    for value in (env.get("PROFILE_USERNAME"), cfg.get("username"),
                  env.get("GITHUB_REPOSITORY_OWNER")):
        if value and value.strip():
            return value.strip()
    try:
        return subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit('Set "username" in profile.json (or log in with `gh auth login`).')


# ---------------------------------------------------------------- data

def token() -> str:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit("No token found. Set GITHUB_TOKEN or run `gh auth login`.")


def fetch(login: str) -> dict:
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token()}",
                 "User-Agent": "github-profile-galaxy"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def unwrap(payload: dict) -> dict:
    """Accepts a raw GraphQL response ({"data": {"user": ...}}) or just the user."""
    if "errors" in payload:
        raise SystemExit(f"GitHub API error: {payload['errors']}")
    user = payload.get("data", {}).get("user") if "data" in payload else payload
    if not user:
        raise SystemExit("GitHub returned no user. Check the username in profile.json.")
    return user


def longest_streak(days: list[dict]) -> int:
    best = run = 0
    for d in sorted(days, key=lambda d: d["date"]):
        run = run + 1 if d["contributionCount"] > 0 else 0
        best = max(best, run)
    return best


def summarize(user: dict, login: str, max_projects: int = 6) -> dict:
    # The profile repo itself (named like the user) is left out.
    repos = [r for r in user["repositories"]["nodes"] if r["name"].lower() != login.lower()]
    langs: dict[str, dict] = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            slot = langs.setdefault(n, {"name": n, "size": 0,
                                        "color": e["node"]["color"] or FALLBACK_COLOR})
            slot["size"] += e["size"]
    total = sum(l["size"] for l in langs.values()) or 1
    stack = sorted(langs.values(), key=lambda l: -l["size"])
    for l in stack:
        l["pct"] = l["size"] / total
    stack = [l for l in stack if l["pct"] >= 0.01][:6]

    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    projects = sorted(repos, key=lambda r: (r["stargazerCount"], r["pushedAt"]),
                      reverse=True)[:max_projects]
    return {
        "login": login,
        "repos": repos,
        "projects": projects,
        "stack": stack,
        "stars": sum(r["stargazerCount"] for r in repos),
        "contributions": cal["totalContributions"],
        "streak": longest_streak(days),
        "followers": user["followers"]["totalCount"],
    }


# ---------------------------------------------------------------- helpers

def x(s) -> str:
    return escape(str(s), quote=True)


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def ago(iso: str, now: datetime | None = None) -> str:
    then = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    days = ((now or datetime.now(timezone.utc)) - then).days
    if days < 1:
        return "today"
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def wrap(text: str, width: int, lines: int) -> list[str]:
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}".strip()
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: width - 1].rstrip() + "…"
    return out


BASE_STYLE = f"""
  .t {{ font-family: {SANS}; }}
  .m {{ font-family: {MONO}; }}
  .tw {{ animation: tw 4s ease-in-out infinite; }}
  .blink {{ animation: blink 1.1s steps(1) infinite; }}
  @keyframes tw {{ 0%,100% {{ opacity: .15 }} 50% {{ opacity: .9 }} }}
  @keyframes blink {{ 50% {{ opacity: 0 }} }}
  @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
"""


def panel_defs(uid: str, w: int, h: int, c: dict) -> str:
    """Night-sky panel with four soft nebula glows."""
    glows = (list(c["glows"]) + DEFAULTS["colors"]["glows"])[:4]
    spots = [(".18", ".05", ".45", ".35"), (".78", ".12", ".4", ".28"),
             (".62", "1", ".45", ".30"), ("1", ".9", ".3", ".22")]
    grads = "".join(
        f'<radialGradient id="{uid}g{i}" cx="{gx}" cy="{gy}" r="{gr}">'
        f'<stop offset="0" stop-color="{x(col)}" stop-opacity="{op}"/>'
        f'<stop offset="1" stop-color="{x(col)}" stop-opacity="0"/></radialGradient>'
        for i, (col, (gx, gy, gr, op)) in enumerate(zip(glows, spots)))
    layers = "".join(f'<rect width="{w}" height="{h}" fill="url(#{uid}g{i})"/>' for i in range(4))
    sky = (list(c["sky"]) + DEFAULTS["colors"]["sky"])[:2]
    return f"""
  <defs>
    <linearGradient id="{uid}bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{x(sky[0])}"/><stop offset="1" stop-color="{x(sky[1])}"/>
    </linearGradient>
    {grads}
    <clipPath id="{uid}clip"><rect width="{w}" height="{h}" rx="16"/></clipPath>
  </defs>
  <g clip-path="url(#{uid}clip)">
    <rect width="{w}" height="{h}" fill="url(#{uid}bg)"/>
    {layers}
  </g>
  <rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="16" fill="none" stroke="{x(c["accent"])}" stroke-opacity=".45"/>"""


def star_field(rng: random.Random, w: int, h: int, n: int) -> str:
    out = []
    for i in range(n):
        cx, cy = rng.uniform(4, w - 4), rng.uniform(4, h - 4)
        r = rng.choice([0.5, 0.6, 0.7, 0.9, 1.1])
        cls = ' class="tw"' if i % 3 == 0 else ""
        delay = f' style="animation-delay:{rng.uniform(0, 4):.2f}s"' if cls else ""
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="#fff" '
                   f'opacity="{rng.uniform(.2, .7):.2f}"{cls}{delay}/>')
    return "\n  ".join(out)


def svg(w: int, h: int, body: str, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{x(title)}">\n'
            f'  <title>{x(title)}</title>\n  <style>{BASE_STYLE}</style>\n{body}\n</svg>\n')


def footer(w: int, h: int) -> str:
    return (f'<text x="{w - 18}" y="{h - 10}" text-anchor="end" class="m" font-size="9" '
            f'fill="#8088b8" opacity=".7">updated daily</text>')


# ---------------------------------------------------------------- cards

def galaxy(s: dict, c: dict) -> str:
    w, h = 840, 320
    login = s["login"]
    rng = random.Random(login)
    cx, cy, tilt, squash = 590, 165, math.radians(-16), 0.38
    stack = s["stack"] or [{"name": "Code", "pct": 1.0, "color": c["accent"]}]
    arms = stack if len(stack) > 1 else stack * 2

    def project(px: float, py: float) -> tuple:
        py *= squash
        return (cx + px * math.cos(tilt) - py * math.sin(tilt),
                cy + px * math.sin(tilt) + py * math.cos(tilt))

    def spiral(arm: int, theta: float) -> tuple:
        r = 14 * math.exp(0.24 * theta)
        a = theta + 2 * math.pi * arm / len(arms)
        return r * math.cos(a), r * math.sin(a), r

    dots = []
    for i, lang in enumerate(arms):
        for _ in range(max(30, round(420 * lang["pct"]))):
            t = 0.8 + (3.6 * math.pi - 0.8) * math.sqrt(rng.random())
            px, py, r = spiral(i, t)
            px += rng.gauss(0, 2 + r * 0.055)
            py += rng.gauss(0, 2 + r * 0.055)
            X, Y = project(px, py)
            cls = ' class="tw"' if rng.random() < .25 else ""
            delay = f' style="animation-delay:{rng.uniform(0, 4):.2f}s"' if cls else ""
            dots.append(f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="{rng.uniform(.6, 1.9):.1f}" '
                        f'fill="{x(lang["color"])}" opacity="{rng.uniform(.35, .95):.2f}"{cls}{delay}/>')

    # Repositories: bright stars spread evenly around the galaxy, haloed in the
    # color of their main language. Labels stay inside the card and never overlap.
    labels, boxes = [], []
    shown = s["repos"][:8]
    for k, repo in enumerate(shown):
        edges = repo["languages"]["edges"]
        tint = (edges[0]["node"]["color"] if edges else None) or c["accent"]
        a = -math.pi / 2 + 0.35 + 2 * math.pi * k / len(shown)
        X, Y = project((150 + 45 * (k % 2)) * math.cos(a), (150 + 45 * (k % 2)) * math.sin(a))
        size = 2.6 + 1.6 * math.log2(1 + repo["stargazerCount"])
        text_w = (len(repo["name"]) + len(str(repo["stargazerCount"])) + 3) * 6.8
        gap = size + 6
        base = min(max(Y + 3.5, 24), h - 24)

        def spot(side: str, ly: float) -> tuple:
            x1 = X + gap if side == "start" else X - gap - text_w
            return side, x1, ly

        def clash(x1: float, ly: float) -> float:
            if x1 < 12 or x1 + text_w > w - 12 or ly < 20 or ly > h - 20:
                return 1e9
            return sum(max(0.0, min(x1 + text_w, b2) - max(x1, b1)) * max(0.0, 16 - abs(ly - by))
                       for b1, b2, by in boxes)

        # Try the natural side first, then the other side, then nudge up and down
        # in small steps; keep the first free spot (or the least crowded one).
        first = "start" if X + gap + text_w < w - 12 else "end"
        other = "end" if first == "start" else "start"
        tries = [spot(sd, base + d) for d in (0, 16, -16, 32, -32, 48, -48) for sd in (first, other)]
        anchor, x1, ly = min(tries, key=lambda t: (clash(t[1], t[2]) > 0, clash(t[1], t[2]), abs(t[2] - base)))
        boxes.append((x1, x1 + text_w, ly))
        tx = x1 if anchor == "start" else x1 + text_w
        labels.append(
            f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="{size + 5:.1f}" fill="{x(tint)}" opacity=".35"/>'
            f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="{size:.1f}" fill="#fff"/>'
            f'<text x="{tx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="t" '
            f'font-size="11" font-weight="700" fill="#f4f5ff">{x(repo["name"])} '
            f'<tspan fill="{x(c["accent_light"])}">★ {repo["stargazerCount"]}</tspan></text>')

    legend = []
    for i, l in enumerate(s["stack"][:5]):
        y = 208 + i * 19
        legend.append(
            f'<circle cx="36" cy="{y - 4}" r="4.5" fill="{x(l["color"])}"/>'
            f'<text x="48" y="{y}" class="t" font-size="12" font-weight="700" fill="#eef0ff">{x(l["name"])}</text>'
            f'<text x="196" y="{y}" text-anchor="end" class="m" font-size="11" fill="#c9cdf5">{l["pct"] * 100:.0f}%</text>')
    if not legend:
        legend.append('<text x="32" y="208" class="t" font-size="11" fill="#c9cdf5">No languages yet.</text>')

    body = f"""{panel_defs("ga", w, h, c)}
  {star_field(rng, w, h, 110)}
  <defs>
    <radialGradient id="core">
      <stop offset="0" stop-color="#ffffff" stop-opacity=".95"/>
      <stop offset=".25" stop-color="#c7d2fe" stop-opacity=".55"/>
      <stop offset="1" stop-color="{x(c["accent"])}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <g transform="rotate(-16 {cx} {cy})">
    <ellipse cx="{cx}" cy="{cy}" rx="62" ry="26" fill="url(#core)">
      <animate attributeName="opacity" values=".75;1;.75" dur="5s" repeatCount="indefinite"/>
    </ellipse>
  </g>
  {"".join(dots)}
  <circle cx="{cx}" cy="{cy}" r="3.2" fill="#fff"/>
  {"".join(labels)}
  <text x="32" y="46" class="m" font-size="10" font-weight="700" letter-spacing="2.5" fill="{x(c["accent"])}">REPO GALAXY</text>
  <text x="32" y="80" class="t" font-size="26" font-weight="800" fill="#ffffff">@{x(login)}</text>
  <text x="32" y="104" class="t" font-size="12" font-weight="700" fill="{x(c["accent_light"])}">{plural(s["stars"], "star")} · {plural(len(s["repos"]), "repository", "repositories")}</text>
  <text x="32" y="124" class="t" font-size="11" fill="#c9cdf5">Each bright star is a repository, sized by its stars.</text>
  <text x="32" y="184" class="m" font-size="9" font-weight="700" letter-spacing="2.5" fill="{x(c["accent"])}">ARMS</text>
  {"".join(legend)}
  {footer(w, h)}"""
    return svg(w, h, body, f"Repo galaxy for @{login}")


def donut(cx: float, cy: float, langs: list) -> str:
    r, circ = 22, 2 * math.pi * 22
    out = [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#2a2f55" stroke-width="7"/>']
    start = 0.0
    for l in langs:
        length = circ * l["pct"]
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{x(l["color"])}" '
                   f'stroke-width="7" stroke-dasharray="{length:.2f} {circ:.2f}" '
                   f'stroke-dashoffset="{-start:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        start += length
    top = langs[0]["pct"] * 100 if langs else 0
    out.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" class="m" font-size="11" '
               f'font-weight="700" fill="#fff">{top:.0f}%</text>')
    return "".join(out)


def projects(s: dict, c: dict, now: datetime | None = None) -> str:
    items = s["projects"]
    w, pad, gap, ch = 840, 24, 16, 140
    cols = 1 if len(items) <= 1 else 2
    cw = (w - 2 * pad - gap * (cols - 1)) / cols
    rows = max(1, math.ceil(len(items) / cols))
    h = 74 + rows * (ch + gap) + 14
    rng = random.Random(s["login"] + "p")
    accent, light = x(c["accent"]), x(c["accent_light"])

    cards = []
    for i, repo in enumerate(items):
        x0 = pad + (i % cols) * (cw + gap)
        y0 = 74 + (i // cols) * (ch + gap)
        edges = repo["languages"]["edges"]
        total = sum(e["size"] for e in edges) or 1
        langs = [{"pct": e["size"] / total, "color": e["node"]["color"] or FALLBACK_COLOR}
                 for e in edges]
        text_w = int((cw - (130 if langs else 40)) / 6.9)
        desc = wrap(repo["description"] or "No description yet.", text_w, 2)
        desc_svg = "".join(
            f'<text x="{x0 + 16}" y="{y0 + 76 + j * 15}" class="m" font-size="11" fill="#c9cdf5">{x(line)}</text>'
            for j, line in enumerate(desc))
        pills, px = [], x0 + 16
        for t in repo["repositoryTopics"]["nodes"][:3]:
            name = t["topic"]["name"]
            pw = len(name) * 6 + 18
            pills.append(f'<rect x="{px}" y="{y0 + 98}" width="{pw}" height="17" rx="8.5" fill="#1a1f45" stroke="{accent}" stroke-opacity=".6"/>'
                         f'<text x="{px + pw / 2}" y="{y0 + 110}" text-anchor="middle" class="m" font-size="9" fill="#b9befa">{x(name)}</text>')
            px += pw + 6
        ring = donut(x0 + cw - 50, y0 + 78, langs) if langs else ""
        cards.append(f"""
  <a href="{x(repo["url"])}">
  <rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="10" fill="#0b0f26" fill-opacity=".72" stroke="{accent}" stroke-opacity=".55"/>
  <line x1="{x0}" y1="{y0 + 24}" x2="{x0 + cw}" y2="{y0 + 24}" stroke="{accent}" stroke-opacity=".3"/>
  <text x="{x0 + 14}" y="{y0 + 16}" class="m" font-size="9.5" fill="#b9befa">• {x(repo["name"])}</text>
  <circle cx="{x0 + cw - 14}" cy="{y0 + 12}" r="3" fill="#8088b8"/>
  <text x="{x0 + 16}" y="{y0 + 52}" class="m" font-size="15" font-weight="700" fill="#fff">{x(repo["name"])} <tspan class="blink" fill="{light}">_</tspan></text>
  {desc_svg}
  {"".join(pills)}
  {ring}
  <text x="{x0 + 16}" y="{y0 + ch - 10}" class="m" font-size="10" fill="{light}">★ {repo["stargazerCount"]}   <tspan fill="#8088b8">updated {ago(repo["pushedAt"], now)}</tspan></text>
  </a>""")
    if not cards:
        cards.append(f'<text x="{w / 2}" y="{74 + ch / 2}" text-anchor="middle" class="m" '
                     f'font-size="13" fill="#c9cdf5">No public repositories yet.</text>')

    body = f"""{panel_defs("pr", w, h, c)}
  {star_field(rng, w, h, 40)}
  <text x="{pad}" y="38" class="m" font-size="11" letter-spacing="2" fill="{light}">PROJECTS.LIST</text>
  <text x="{pad + 140}" y="38" class="m" font-size="10" fill="#c9cdf5">./projects.sh --all</text>
  <text x="{w - pad}" y="38" text-anchor="end" class="m" font-size="10" fill="#c9cdf5">{plural(len(items), "project")}</text>
  <line x1="{pad}" y1="50" x2="{w - pad}" y2="50" stroke="{accent}" stroke-opacity=".45"/>
  {"".join(cards)}
  {footer(w, h)}"""
    return svg(w, h, body, "Projects")


def stack(s: dict, c: dict) -> str:
    langs = s["stack"]
    w = 840
    h = 112 + 30 * max(1, len(langs)) + 30
    rng = random.Random(s["login"] + "s")
    rows = []
    for i, l in enumerate(langs):
        y = 108 + i * 30
        bar = 380 * max(l["pct"], 0.02)
        col = x(l["color"])
        rows.append(
            f'<circle cx="56" cy="{y - 4}" r="4.5" fill="{col}"/>'
            f'<text x="70" y="{y}" class="t" font-size="13" font-weight="700" fill="#eef0ff">{x(l["name"])}</text>'
            f'<text x="330" y="{y}" text-anchor="end" class="m" font-size="12" font-weight="700" fill="{col}">{l["pct"] * 100:.0f}%</text>'
            f'<rect x="372" y="{y - 9}" width="380" height="7" rx="3.5" fill="#262b4f"/>'
            f'<rect x="372" y="{y - 9}" width="{bar:.1f}" height="7" rx="3.5" fill="{col}">'
            f'<animate attributeName="width" from="0" to="{bar:.1f}" dur="1.4s" begin="{0.15 * i:.2f}s" '
            f'calcMode="spline" keySplines=".2 .8 .2 1" keyTimes="0;1" fill="freeze"/></rect>')
    if not rows:
        rows.append('<text x="56" y="108" class="m" font-size="12" fill="#c9cdf5">No languages yet.</text>')
    light = x(c["accent_light"])
    body = f"""{panel_defs("st", w, h, c)}
  {star_field(rng, w, h, 40)}
  <rect x="24" y="22" width="{w - 48}" height="{h - 44}" rx="12" fill="#0b0f26" fill-opacity=".6" stroke="{x(c["accent"])}" stroke-opacity=".5"/>
  <text x="44" y="60" class="t" font-size="22" font-weight="800" fill="#fff">Language Stack</text>
  <text x="46" y="80" class="m" font-size="11" font-weight="700" fill="{light}">Repository-weighted technologies</text>
  <text x="{w - 60}" y="58" text-anchor="end" class="m" font-size="12" font-weight="700" fill="{light}">&gt; stack.scan</text>
  <text x="{w - 50}" y="58" class="m blink" font-size="12" font-weight="700" fill="{light}">_</text>
  {"".join(rows)}
  {footer(w, h)}"""
    return svg(w, h, body, "Language stack")


ICONS = {
    # GitHub mark, scaled to a 14px box.
    "github": '<path transform="translate(-7 -7) scale(.875)" fill="#fff" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/>',
    "web": '<circle r="6" fill="none" stroke="#fff" stroke-width="1.4"/><ellipse rx="2.6" ry="6" fill="none" stroke="#fff" stroke-width="1.2"/><line x1="-6" x2="6" stroke="#fff" stroke-width="1.2"/>',
    "heart": '<path fill="#ff8fb8" d="M0 5.5C-4.5 2.6-6.3.4-6.3-2c0-1.8 1.4-3.3 3.2-3.3 1.3 0 2.4.7 3.1 1.8.7-1.1 1.8-1.8 3.1-1.8 1.8 0 3.2 1.5 3.2 3.3 0 2.4-1.8 4.6-6.3 7.5z"/>',
    "mail": '<rect x="-6.5" y="-4.5" width="13" height="9" rx="1.5" fill="none" stroke="#fff" stroke-width="1.3"/><path d="M-6 -3.5 0 1 6 -3.5" fill="none" stroke="#fff" stroke-width="1.3"/>',
    "in": '<text y="4" text-anchor="middle" font-family="Arial,sans-serif" font-size="11" font-weight="700" fill="#fff">in</text>',
    "link": '<path d="M-1.5 2.5-3 4a2.5 2.5 0 0 1-3.5-3.5l2.5-2.5a2.5 2.5 0 0 1 3.5 0M1.5-2.5 3-4a2.5 2.5 0 0 1 3.5 3.5L4 2a2.5 2.5 0 0 1-3.5 0" fill="none" stroke="#fff" stroke-width="1.4" stroke-linecap="round"/>',
}


def pill(i: int, link: dict, c: dict) -> str:
    label, value = link["label"], link["value"]
    w = 46 + max(len(value), len(label)) * 7.2 + 14
    h = 46
    uid = f"pl{i}"
    icon = ICONS.get(link.get("icon", ""), ICONS["link"])
    body = f"""
  <defs>
    <linearGradient id="{uid}s" x1="0" x2="1">
      <stop offset="0" stop-color="#c7d2fe"/><stop offset=".5" stop-color="{x(c["accent"])}"/><stop offset="1" stop-color="#e9d5ff"/>
    </linearGradient>
    <linearGradient id="{uid}b" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#151a3d"/><stop offset="1" stop-color="#0a0d22"/>
    </linearGradient>
  </defs>
  <rect x="1.5" y="1.5" width="{w - 3:.1f}" height="{h - 3}" rx="{(h - 3) / 2}" fill="url(#{uid}b)" stroke="url(#{uid}s)" stroke-width="2"/>
  <circle cx="24" cy="23" r="12" fill="#2a2f55"/>
  <g transform="translate(24 23)">{icon}</g>
  <text x="44" y="19" class="t" font-size="9" font-weight="700" fill="{x(c["accent_light"])}">{x(label)}</text>
  <text x="44" y="33" class="t" font-size="12" font-weight="700" fill="#fff">{x(value)}</text>"""
    return svg(round(w), h, body, f"{label}: {value}")


# ---------------------------------------------------------------- readme

def stats_line(s: dict) -> str:
    # HTML tags, because the template puts this inside a <p>, where Markdown isn't parsed.
    return (f"<b>{len(s['repos'])}</b> public {'repository' if len(s['repos']) == 1 else 'repositories'}, "
            f"<b>{s['stars']}</b> {'star' if s['stars'] == 1 else 'stars'}, "
            f"<b>{s['contributions']}</b> contributions in the last year, "
            f"a longest streak of <b>{s['streak']}</b> {'day' if s['streak'] == 1 else 'days'} "
            f"and <b>{s['followers']}</b> {'follower' if s['followers'] == 1 else 'followers'}.")


def resolve_links(links: list, login: str) -> list:
    out = []
    for link in links:
        out.append({k: (str(v).replace("{username}", login)) for k, v in link.items()})
    return out


def links_html(links: list) -> str:
    return "\n  ".join(
        f'<a href="{x(l["url"])}"><img src="assets/link-{i}.svg" alt="{x(l["label"])}: {x(l["value"])}" height="46"></a>'
        for i, l in enumerate(links, 1))


def render_readme(tpl: str, s: dict, cfg: dict, links: list) -> str:
    values = {
        "NAME": x(cfg["name"]),
        "TAGLINE": x(cfg["tagline"]),
        "USERNAME": x(s["login"]),
        "STATS": stats_line(s),
        "LINKS": links_html(links),
        "SECTION_PROJECTS": cfg["sections"]["projects"],
        "SECTION_STACK": cfg["sections"]["stack"],
        "SECTION_LINKS": cfg["sections"]["links"],
    }
    for key, value in values.items():
        tpl = tpl.replace("{{" + key + "}}", str(value))
    return tpl


def build(payload: dict, cfg: dict, login: str, root: Path = ROOT,
          now: datetime | None = None) -> dict:
    """Writes assets/*.svg and README.md under root. Returns the summary."""
    s = summarize(unwrap(payload), login, int(cfg["max_projects"]))
    c = cfg["colors"]
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    for old in assets.glob("link-*.svg"):
        old.unlink()
    (assets / "galaxy.svg").write_text(galaxy(s, c), encoding="utf-8")
    (assets / "projects.svg").write_text(projects(s, c, now), encoding="utf-8")
    (assets / "stack.svg").write_text(stack(s, c), encoding="utf-8")
    links = resolve_links(cfg["links"], login)
    for i, link in enumerate(links, 1):
        (assets / f"link-{i}.svg").write_text(pill(i, link, c), encoding="utf-8")
    tpl = (root / "README.template.md").read_text(encoding="utf-8")
    (root / "README.md").write_text(render_readme(tpl, s, cfg, links), encoding="utf-8")
    return s


def main(argv: list | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, help="build from a saved GraphQL response instead of the API")
    ap.add_argument("--root", type=Path, default=ROOT, help="folder with profile.json and README.template.md")
    args = ap.parse_args(argv)
    cfg = load_config(args.root / "profile.json")
    login = resolve_username(cfg)
    payload = json.loads(args.data.read_text(encoding="utf-8")) if args.data else fetch(login)
    s = build(payload, cfg, login, args.root)
    print(stats_line(s).replace("<b>", "").replace("</b>", ""))


if __name__ == "__main__":
    main()
