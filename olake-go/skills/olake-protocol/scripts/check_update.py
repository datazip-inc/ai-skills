#!/usr/bin/env python3
"""Say when the installed OLake skills are behind the ai-skills master branch, at most once a day.

Prints one line for the agent when an update is available, with the command that applies it, and nothing
otherwise: up to date, checked in the last 24 hours, offline, a GitHub error, an install it cannot place
(a checkout on another branch, a copy), or a plugin from another marketplace, such as Claude's plugin
directory, which serves its own version. Never updates anything itself; the agent asks the user first.

It works out how the skills were installed from where this script lives:
  - Claude Code plugin (~/.claude/plugins/cache/...): for every installed plugin of the same marketplace, its
    commit in installed_plugins.json against master, counting only changes under that plugin's folder.
  - A clone of ai-skills on master: HEAD against master. On another branch: nothing (skills work).
  - npx skills (a skill folder listed in ~/.agents/.skill-lock.json or a project's skills-lock.json): each
    ai-skills entry's folder hash against the same folder on master.

  check_update.py                # the check, once a day
  check_update.py --force        # ignore the daily limit
  check_update.py --path <dir>   # check the install that holds <dir> instead of this script's
  check_update.py --out <file>   # write the line to <file> instead (empty when none): the plugin hook runs
                                 # it in the background and shows the line on a later prompt

A check that cannot finish (offline, rate limited, killed) is tried again after an hour, not a day.
OLAKE_SKILLS_UPDATE_CHECK=off turns it off. Network calls time out after 3 seconds.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = "datazip-inc/ai-skills"
MARKETPLACE = "olake-ai-skills"  # the name in this repo's .claude-plugin/marketplace.json
API = f"https://api.github.com/repos/{REPO}"
TIMEOUT = 3
DAY = 24 * 3600
RETRY = 3600
ASK = "Ask the user once, before the task, whether to update; on yes run it. On no, do not ask again today."


def get(url, accept="application/vnd.github+json"):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "olake-skills-update-check"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read().decode()
    return body if accept.endswith(".sha") else json.loads(body)


def under(path, folder):
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def plugin(here):
    """Return the update line for a Claude Code plugin install, '' when current, None when not a plugin.
    Checks every installed plugin of the same marketplace (olake-ui, olake-helm, olake-dev too), since only
    olake-go has the hook that runs this check."""
    record = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
    if not under(here, Path.home() / ".claude" / "plugins" / "cache") or not record.is_file():
        return None
    installs = json.loads(record.read_text()).get("plugins", {})
    marketplace = next(
        (key.partition("@")[2] for key, entries in installs.items() for entry in entries
         if under(here, Path(entry.get("installPath", "")).resolve())),
        None,
    )
    if not marketplace:
        return None
    if marketplace != MARKETPLACE:
        return ""  # not served from master
    compares, behind = {}, []
    for key, entries in sorted(installs.items()):
        if key.partition("@")[2] != marketplace or not entries:
            continue
        entry = entries[0]
        commit = entry.get("gitCommitSha")
        folder = (entry.get("entryDeclarations") or {}).get("relativeSource", "").removeprefix("./").rstrip("/")
        if not commit or not folder:
            continue
        if commit not in compares:
            compares[commit] = get(f"{API}/compare/{commit}...master")
        changed = [f["filename"] for f in compares[commit].get("files", []) if f["filename"].startswith(folder + "/")]
        if changed:
            behind.append((key, len(changed)))
    if not behind:
        return ""
    updates = " && ".join(f"claude plugin update {key}" for key, _ in behind)
    what = ", ".join(f"{key} ({n} file(s) changed)" for key, n in behind)
    return (
        f"OLake skills update available: {what} on master. Command: claude plugin marketplace update "
        f"{marketplace} && {updates} . It loads after /reload-plugins or in the next session. To update on its "
        f"own from now on, see olake-protocol references/install.md#updates. {ASK}"
    )


def lock_files(here):
    """The npx lock files that can list this install: the global one and the nearest project one."""
    found = [(Path.home() / ".agents" / ".skill-lock.json", "-g")]
    for folder in [here, *here.parents]:
        if (folder / "skills-lock.json").is_file():
            found.append((folder / "skills-lock.json", "-p"))
            break
    return [(path, scope) for path, scope in found if path.is_file()]


def npx(here):
    """Return the update line for an npx skills install, '' when current, None when not one."""
    skill = next((p.name for p in [here, *here.parents] if (p / "SKILL.md").is_file()), None)
    if not skill:
        return None
    for path, scope in lock_files(here):
        skills = json.loads(path.read_text()).get("skills", {})
        if skills.get(skill, {}).get("source") != REPO:
            continue
        ours = {name: entry for name, entry in skills.items() if entry.get("source") == REPO}
        tree = get(f"{API}/git/trees/master?recursive=1")
        latest = {t["path"]: t["sha"] for t in tree.get("tree", []) if t.get("type") == "tree"}
        stale = sorted(
            name for name, entry in ours.items()
            if latest.get(str(Path(entry.get("skillPath", "")).parent)) not in (None, entry.get("skillFolderHash"))
        )
        if not stale:
            return ""
        return (
            f"OLake skills update available: {', '.join(stale)} changed on master. Command: "
            f"npx skills update {' '.join(stale)} {scope} -y . It loads in the next session. {ASK}"
        )
    return None


def git(*args, cwd):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=TIMEOUT).stdout.strip()


def clone(here):
    """Return the update line for a clone on master, '' when current, None when not one."""
    try:
        root = git("rev-parse", "--show-toplevel", cwd=here)
        if not root or REPO not in git("remote", "get-url", "origin", cwd=root):
            return None
        # A checkout on another branch is someone working on the skills: never nag there, and do not let
        # the npx check claim it because a lock file elsewhere lists the same skill names.
        if git("rev-parse", "--abbrev-ref", "HEAD", cwd=root) != "master":
            return ""
        head = git("rev-parse", "HEAD", cwd=root)
    except (OSError, subprocess.SubprocessError):
        return None
    latest = get(f"{API}/commits/master", accept="application/vnd.github.sha")
    if latest.strip() == head:
        return ""
    return f"OLake skills update available: the clone at {root} is behind master. Command: git -C {root} pull --ff-only . {ASK}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="ignore the once-a-day limit")
    parser.add_argument("--path", help="a folder of the install to check (default: this script's)")
    parser.add_argument("--out", help="write the line to this file instead of printing it (empty when none)")
    args = parser.parse_args()
    if os.environ.get("OLAKE_SKILLS_UPDATE_CHECK", "").lower() in ("off", "0", "false", "no"):
        return
    here = Path(args.path or __file__).resolve()
    if here.is_file():
        here = here.parent
    stamp = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "olake-skills" / "update-check"
    if not args.force and stamp.is_file() and time.time() - stamp.stat().st_mtime < DAY:
        return
    # Claim the check for RETRY seconds only, so parallel runs do not repeat it and a check that never
    # finishes is tried again in an hour; a finished check holds the stamp for a day.
    mark(stamp, time.time() - DAY + RETRY)
    # The clone check comes before npx: a lock file lists skills by name, not by where they are.
    line = None
    for check in (plugin, clone, npx):
        try:
            line = check(here)
        except Exception:  # offline, rate limited, an unexpected file: stay quiet, never block the task
            return
        if line is not None:
            break
    mark(stamp, time.time())
    if args.out:
        try:
            Path(args.out).write_text(line or "")
        except OSError:
            pass
    elif line:
        print(line)


def mark(stamp, when):
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        os.utime(stamp, (when, when))
    except OSError:
        pass


if __name__ == "__main__":
    main()
