#!/usr/bin/env python3
"""Bump olake-go/OLAKE_VERSION to a new OLake release and update everything that pins it.

Every olake PR declares its effect on the skills in its description, enforced by olake's AI skills
check (like its Documentation check):
  - [x] AI skills PR: https://github.com/datazip-inc/ai-skills/pull/<n>
  - [x] N/A

Steps:
  1. target tag: the argument, else the latest release of datazip-inc/olake (drafts and pre-releases
     are never "latest")
  2. exit 0 without changes when the target is the current version or older: never downgrades
  3. collect the ai-skills PRs linked from the olake PRs between the current version and the target
     (all releases in between, not only the last one). If any is not merged yet, hold: exit 0 without
     changes, so the next run bumps once they are
  4. write the tag to olake-go/OLAKE_VERSION
  5. rewrite every github.com/datazip-inc/olake/(blob|tree)/<tag>/ link in olake-go/**/*.md
  6. run tools/gen_config_refs.py and tools/gen_matrix.py
  7. add "Bump OLake to <tag>." under "### Changed" of the first CHANGELOG.md section

  python tools/bump_olake.py           # bump to the latest release
  python tools/bump_olake.py v1.2.0    # bump to one release
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "olake-go" / "OLAKE_VERSION"
CHANGELOG = ROOT / "CHANGELOG.md"
API = "https://api.github.com/repos/datazip-inc"
VERSION_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
OLAKE_LINK_RE = re.compile(r"(github\.com/datazip-inc/olake/(?:blob|tree)/)v\d+\.\d+\.\d+/")
SKILLS_PR_RE = re.compile(r"-\s*\[\s*[xX]\s*\]\s*AI skills PR:[^\n]*?github\.com/datazip-inc/ai-skills/pull/(\d+)")


def api(path):
    request = urllib.request.Request(f"{API}/{path}", headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))


def parse(tag):
    match = VERSION_RE.match(tag)
    if not match:
        sys.exit(f"not a vX.Y.Z tag: {tag!r}")
    return tuple(int(part) for part in match.groups())


def unmerged_skills_prs(current, target):
    """Return the ai-skills PRs linked from olake PRs in current...target that are not merged."""
    compare = api(f"olake/compare/{current}...{target}?per_page=100")
    commits = compare["commits"]
    page = 2
    while len(commits) < compare["total_commits"]:
        batch = api(f"olake/compare/{current}...{target}?per_page=100&page={page}")["commits"]
        if not batch:
            break
        commits += batch
        page += 1

    olake_prs = {}
    for commit in commits:
        for pr in api(f"olake/commits/{commit['sha']}/pulls"):
            olake_prs[pr["number"]] = pr
    pending = []
    for number, pr in sorted(olake_prs.items()):
        for skills_number in SKILLS_PR_RE.findall(pr.get("body") or ""):
            skills_pr = api(f"ai-skills/pulls/{skills_number}")
            if not skills_pr["merged_at"]:
                pending.append(f"{skills_pr['html_url']} ({skills_pr['state']}, linked from olake PR #{number})")
    return pending


def rewrite_links(tag):
    for path in sorted((ROOT / "olake-go").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        new = OLAKE_LINK_RE.sub(rf"\g<1>{tag}/", text)
        if new != text:
            path.write_text(new, encoding="utf-8")


def add_changelog_entry(tag):
    lines = CHANGELOG.read_text(encoding="utf-8").splitlines(keepends=True)
    entry = f"- Bump OLake to `{tag}`.\n"
    start = next(i for i, line in enumerate(lines) if line.startswith("## "))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    changed = next((i for i in range(start, end) if lines[i].strip() == "### Changed"), None)
    if changed is None:
        while end > start and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = ["\n", "### Changed\n", "\n", entry]
    else:
        at = changed + 1
        while at < end and not lines[at].strip():
            at += 1
        while at < end and lines[at].strip():
            at += 1
        lines.insert(at, entry)
    CHANGELOG.write_text("".join(lines), encoding="utf-8")


def main():
    current = VERSION_FILE.read_text(encoding="utf-8").strip()
    target = sys.argv[1] if len(sys.argv) > 1 else api("olake/releases/latest")["tag_name"]
    if parse(target) <= parse(current):
        print(f"OLAKE_VERSION is {current}; {target} is not newer, nothing to do")
        return 0

    pending = unmerged_skills_prs(current, target)
    if pending:
        print(f"holding OLake at {current}: {target} needs these ai-skills PRs merged first")
        print(*(f"  - {pr}" for pr in pending), sep="\n")
        return 0

    VERSION_FILE.write_text(f"{target}\n", encoding="utf-8")
    rewrite_links(target)
    for script in ("gen_config_refs.py", "gen_matrix.py"):
        subprocess.run([sys.executable, str(ROOT / "tools" / script)], check=True)
    add_changelog_entry(target)
    print(f"\nbumped OLake {current} -> {target}")
    print(f"changes: https://github.com/datazip-inc/olake/compare/{current}...{target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
