#!/usr/bin/env python3
"""Regenerate the [ACTIVE_PROJECTS] section of README.md.

Cards come from projects.json (hand-written text: icon, type, description, stack).
Live data comes from the GitHub API: latest release tag and stars. Public repos
that are not in projects.json (and not excluded, forks or archived) get a card
built from their GitHub description, so new projects show up by themselves.

Standard library only. Set GITHUB_TOKEN to raise the API rate limit.
Usage: python3 scripts/update_projects.py [--check]
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
DATA = ROOT / "projects.json"
START = "<!-- PROJECTS:START -->"
END = "<!-- PROJECTS:END -->"
BOX_WIDTH = 34
STAR_COLUMN = 26


def api(path):
    req = urllib.request.Request("https://api.github.com" + path)
    req.add_header("Accept", "application/vnd.github+json")
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def public_repos(owner):
    repos, page = [], 1
    while True:
        batch = api(f"/users/{owner}/repos?type=owner&per_page=100&page={page}")
        if not batch:
            return repos
        repos += [r for r in batch if not r["private"]]
        page += 1


def latest_release(owner, repo):
    rel = api(f"/repos/{owner}/{repo}/releases/latest")
    return rel["tag_name"] if rel else None


def width(text):
    # The star emoji takes two columns in a monospace code block.
    return len(text) + text.count("⭐")


def box(status, version, stars, kind, lang):
    def line(text):
        return "│" + text + " " * (BOX_WIDTH - width(text)) + "│"

    first = f"  STATUS: {status}"
    if version:
        first += "   " + version
    if stars:
        star = f"⭐ {stars}"
        first = (first + "   " if len(first) >= STAR_COLUMN - 2 else first.ljust(STAR_COLUMN)) + star
    return "\n".join([
        "┌" + "─" * BOX_WIDTH + "┐",
        line(first),
        line(f"  TYPE:   {kind}"),
        line(f"  LANG:   {lang}"),
        "└" + "─" * BOX_WIDTH + "┘",
    ])


def card(owner, p, version, stars):
    stack = " ".join(f"`{s}`" for s in p["stack"])
    return f"""<td width="50%" valign="top">

### {p['icon']} {p['title']}

```
{box(p['status'], version, stars, p['type'], p['lang'])}
```

{p['description']}

**STACK:** {stack}

**[📂 VIEW REPOSITORY →](https://github.com/{owner}/{p['repo']})**

</td>"""


def auto_project(repo):
    lang = (repo.get("language") or "Mixed")
    stack = repo.get("topics")[:5] if repo.get("topics") else [lang]
    return {
        "repo": repo["name"],
        "icon": "📦",
        "title": repo["name"],
        "status": "New",
        "type": "Open Source",
        "lang": lang,
        "description": repo["description"],
        "stack": stack,
    }


def build(config):
    owner = config["owner"]
    repos = {r["name"]: r for r in public_repos(owner)}
    listed = {p["repo"] for p in config["projects"]}
    skip = set(config.get("exclude", []))

    new = [
        auto_project(r)
        for name, r in sorted(repos.items(), key=lambda kv: kv[1]["created_at"], reverse=True)
        if name not in listed and name not in skip
        and not r["fork"] and not r["archived"] and r.get("description")
    ]
    for p in new:
        print(f"new repo without a curated card: {p['repo']}", file=sys.stderr)

    cards = []
    for p in new + config["projects"]:
        repo = repos.get(p["repo"])
        if repo is None or repo["archived"]:
            print(f"skipped (not public or archived): {p['repo']}", file=sys.stderr)
            continue
        version = latest_release(owner, p["repo"]) or p.get("version")
        cards.append(card(owner, p, version, repo["stargazers_count"]))

    rows = []
    for i in range(0, len(cards), 2):
        rows.append("<tr>\n" + "\n".join(cards[i:i + 2]) + "\n</tr>")
    return f"""{START}
<div align="center">

<table>
{chr(10).join(rows)}
</table>

</div>
{END}"""


def main():
    config = json.loads(DATA.read_text(encoding="utf-8"))
    text = README.read_text(encoding="utf-8")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    updated = head + build(config) + tail
    if updated == text:
        print("README.md is up to date")
        return 0
    if "--check" in sys.argv:
        print("README.md is out of date")
        return 1
    README.write_text(updated, encoding="utf-8")
    print("README.md updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
