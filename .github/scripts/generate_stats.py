#!/usr/bin/env python3
"""Generate GitHub Stats SVG cards using only fields accessible to GITHUB_TOKEN.

Avoids `repositoriesContributedTo` (blocked for GitHub App installation tokens with
`Resource not accessible by integration`). Uses GraphQL `contributionsCollection`
and public `repositories` + `followers`, with REST fallback for basic counts.
"""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

LOGIN = os.environ.get("STATS_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "yumoz"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "profile")

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#e4e2e2",
        "title": "#2f80ed",
        "label": "#434d58",
        "value": "#2f80ed",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#2d333b",
        "title": "#58a6ff",
        "label": "#adbac7",
        "value": "#58a6ff",
    },
}


def http_json(url: str, payload: dict | None = None, rest: bool = False) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", f"bearer {TOKEN}")
    req.add_header("User-Agent", "yumoz-profile-stats-script")
    req.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def fetch_stats() -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          totalCount
          nodes { stargazers { totalCount } }
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
        }
      }
    }
    """
    result = http_json(
        "https://api.github.com/graphql",
        {"query": query, "variables": {"login": LOGIN}},
    )
    user = (result.get("data") or {}).get("user")
    if user:
        repos = user["repositories"]["nodes"]
        stars = sum(r["stargazers"]["totalCount"] for r in repos)
        cc = user["contributionsCollection"]
        return {
            "Total Stars": stars,
            "Commits (last year)": cc["totalCommitContributions"] or 0,
            "Pull Requests": cc["totalPullRequestContributions"] or 0,
            "Issues": cc["totalIssueContributions"] or 0,
            "Followers": user["followers"]["totalCount"],
            "Public Repos": user["repositories"]["totalCount"],
        }

    # REST fallback for basic metrics if GraphQL is partially unavailable.
    print("GraphQL stats failed, falling back to REST:", result, file=sys.stderr)
    profile = http_json(f"https://api.github.com/users/{LOGIN}", rest=True)
    repos = http_json(f"https://api.github.com/users/{LOGIN}/repos?per_page=100&type=owner", rest=True)
    stars = sum(r.get("stargazers_count", 0) for r in repos if not r.get("fork"))
    return {
        "Total Stars": stars,
        "Commits (last year)": 0,
        "Pull Requests": 0,
        "Issues": 0,
        "Followers": profile.get("followers", 0),
        "Public Repos": profile.get("public_repos", 0),
    }


STAR_PATH = (
    "M12 2l2.95 6.02 6.65.96-4.8 4.68 1.13 6.61L12 17.17l-5.93 3.1 "
    "1.13-6.61-4.8-4.68 6.65-.96L12 2z"
)


def render_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    title = f"{LOGIN}'s GitHub Stats"
    items = list(stats.items())
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="495" height="180" viewBox="0 0 495 180">',
        f'<rect x="0.5" y="0.5" width="494" height="179" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>',
        f'<text x="25" y="34" fill="{t["title"]}" font-family="Segoe UI, Ubuntu, sans-serif" font-size="17" font-weight="600">{html.escape(title)}</text>',
    ]
    for idx, (label, value) in enumerate(items):
        col = idx % 2
        row = idx // 2
        x = 25 + col * 245
        y = 68 + row * 38
        parts.append(
            f'<g transform="translate({x}, {y - 13}) scale(0.85)">'
            f'<path d="{STAR_PATH}" fill="{t["value"]}" opacity="0.9"/></g>'
        )
        parts.append(
            f'<text x="{x + 22}" y="{y}" fill="{t["label"]}" font-family="Segoe UI, Ubuntu, sans-serif" font-size="13">{html.escape(label)}:</text>'
        )
        parts.append(
            f'<text x="{x + 180}" y="{y}" text-anchor="end" fill="{t["value"]}" font-family="Segoe UI, Ubuntu, sans-serif" font-size="14" font-weight="600">{value}</text>'
        )
    parts.append("</svg>")
    svg = "\n".join(parts)
    ET.fromstring(svg)  # Validate XML well-formedness before writing.
    return svg


def main() -> None:
    if "--demo" in sys.argv:
        stats = {
            "Total Stars": 2,
            "Commits (last year)": 120,
            "Pull Requests": 5,
            "Issues": 8,
            "Followers": 3,
            "Public Repos": 11,
        }
        out_dir = "/tmp/yumoz_stats_demo"
    else:
        stats = fetch_stats()
        out_dir = os.path.abspath(OUT_DIR)
    os.makedirs(out_dir, exist_ok=True)
    for name in THEMES:
        path = os.path.join(out_dir, f"stats-{name}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(render_svg(stats, name))
        print(f"Wrote {path} ({os.path.getsize(path)} bytes) with stats={stats}")


if __name__ == "__main__":
    main()
