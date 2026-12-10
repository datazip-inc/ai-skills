#!/usr/bin/env python3
"""Point the agent at olake-protocol when a conversation is about OLake.

UserPromptSubmit: prints one line of context on the first OLake prompt of a session. When the working
folder holds an OLake setup, it also prints one line on the first config question about it ("change the
sync mode to cdc"), which does not say "OLake".
SessionStart: when the working folder holds an OLake setup (configs, stream files, a compose file with
olakego/ images, or the block olake_init.sh writes), prints where it is. After compaction it repeats the
OLake line when the session was about OLake, since compaction can drop it from the context.
A setup made during a session is found on the next config question (checked at most once a minute).
Once a day, when it prints a line, it compares the installed skills' OLAKE_VERSION with the published
one and adds how to update when they differ (3 s timeout, silent on any error).
Prints nothing otherwise. Reads no config values, only file names and the olakego/ image marker.
"""
import json
import os
import re
import sys
import tempfile
import time
import urllib.request

OLAKE = re.compile(r"\bolake\b", re.I)
LAKE = re.compile(r"\b(iceberg|parquet|lakehouse)\b", re.I)
MOVE = re.compile(r"\b(sync\w*|replicat\w*|ingest\w*|cdc|backfill|pipeline)\b", re.I)
SOURCE = re.compile(r"\b(postgres\w*|mysql|mongo\w*|mssql|sql server|oracle|db2|kafka|s3)\b", re.I)
# Only used when the folder holds an OLake setup.
CONFIG = re.compile(
    r"\b(streams?|\w*streams\.json|state\.json|source\.json|destination\.json|sync[_ ]?modes?|cdc|"
    r"full[_ ]refresh|incremental|cursor\w*|normali[sz]\w*|partition\w*|catalog|namespace|"
    r"clear[- ]destination|backfill|chunk\w*|rows?|columns?|tables?)\b",
    re.I,
)

HINT = (
    "This conversation is about OLake. Load the olake-protocol skill with your skill tool first; it routes to the source, "
    "destination and deploy skills. For an error or a pasted log, load olake-troubleshoot."
)
SETUP_HINT = (
    "This folder holds an OLake setup ({where}). For questions about it (streams, sync modes, destination "
    "or catalog, state, errors), load the olake-protocol skill first; for an error, olake-troubleshoot."
)
CONFIG_HINT = (
    "This prompt is about the OLake setup in this folder. Load the olake-protocol skill first; for an "
    "error or a pasted log, load olake-troubleshoot."
)

UPDATE_HINT = (
    "The OLake skills installed here are for OLake {local}; the published skills are for {remote}. Tell "
    "the user to update them: in Claude Code run `claude plugin marketplace update olake-ai-skills`, then "
    "`claude plugin update olake-go@olake-ai-skills` and start a new session; with the skills CLI run "
    "`npx skills update`. Then rerun /olake-init in projects set up with it."
)
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REMOTE_VERSION = "https://raw.githubusercontent.com/datazip-inc/ai-skills/master/olake-go/OLAKE_VERSION"
RESCAN_SECONDS = 60
VERSION_CHECK_SECONDS = 86400

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "target", "dist", "build"}
MAX_DEPTH = 2
MAX_ENTRIES = 3000
COMPOSE_RE = re.compile(r"^(docker-)?compose[\w.-]*\.ya?ml$")


def matches(prompt: str) -> bool:
    if OLAKE.search(prompt):
        return True
    return bool(LAKE.search(prompt) and (MOVE.search(prompt) or SOURCE.search(prompt)))


def marker_path(session_id: str, kind: str = "") -> str:
    name = re.sub(r"[^A-Za-z0-9_-]", "", session_id) + (f"-{kind}" if kind else "")
    return os.path.join(tempfile.gettempdir(), f"olake-skills-{name}")


def once(session_id: str, kind: str = "") -> bool:
    """True the first time it is called for this session and kind."""
    if not session_id:
        return True
    marker = marker_path(session_id, kind)
    if os.path.exists(marker):
        return False
    try:
        open(marker, "w").close()
    except OSError:
        pass
    return True


def file_has(path: str, text: str) -> bool:
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return text in f.read(200_000)
    except OSError:
        return False


def find_setup(cwd: str) -> list:
    """Relative paths that show an OLake setup under cwd, at most MAX_DEPTH folders down."""
    found, seen = [], 0
    if not cwd or not os.path.isdir(cwd):
        return found
    for root, dirs, files in os.walk(cwd):
        depth = root[len(cwd):].count(os.sep)
        dirs[:] = [] if depth >= MAX_DEPTH else sorted(d for d in dirs if d not in SKIP_DIRS)
        seen += len(files) + len(dirs)
        rel = os.path.relpath(root, cwd)
        name = lambda f: f if rel == "." else os.path.join(rel, f)
        if "source.json" in files and "destination.json" in files:
            found.append(f"configs in {'.' if rel == '.' else rel}/")
        for f in files:
            if f.endswith("streams.json"):
                found.append(name(f))
            elif COMPOSE_RE.match(f) and file_has(os.path.join(root, f), "olakego/"):
                found.append(name(f))
        if seen > MAX_ENTRIES or len(found) >= 6:
            break
    agents = os.path.join(cwd, "AGENTS.md")
    if file_has(agents, "<!-- olake-skills:start -->"):
        found.insert(0, "OLake block in AGENTS.md")
    return found[:6]


def fresh(path: str, seconds: int) -> bool:
    try:
        return time.time() - os.path.getmtime(path) < seconds
    except OSError:
        return False


def touch(path: str) -> None:
    try:
        open(path, "w").close()
    except OSError:
        pass


def update_hint() -> str:
    """UPDATE_HINT when the published OLAKE_VERSION differs from the installed one, once a day."""
    stamp = os.path.join(tempfile.gettempdir(), "olake-skills-version-check")
    if fresh(stamp, VERSION_CHECK_SECONDS):
        return ""
    touch(stamp)
    try:
        with open(os.path.join(PLUGIN_ROOT, "OLAKE_VERSION")) as f:
            local = f.read().strip()
        with urllib.request.urlopen(REMOTE_VERSION, timeout=3) as r:
            remote = r.read(64).decode().strip()
    except Exception:
        return ""
    if not re.fullmatch(r"v\d+\.\d+\.\d+", remote) or remote == local:
        return ""
    return UPDATE_HINT.format(local=local, remote=remote)


def has_setup(session_id: str, cwd: str) -> bool:
    """Setup flagged at session start, or found now (a scan with none found is reused for a minute)."""
    if not session_id:
        return bool(find_setup(cwd))
    if os.path.exists(marker_path(session_id, "setup")):
        return True
    none = marker_path(session_id, "nosetup")
    if fresh(none, RESCAN_SECONDS):
        return False
    if find_setup(cwd):
        touch(marker_path(session_id, "setup"))
        return True
    touch(none)
    return False


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    session_id = event.get("session_id", "")
    cwd = event.get("cwd") or os.getcwd()
    lines = []
    if event.get("hook_event_name") == "SessionStart":
        setup = find_setup(cwd)
        if setup:
            if session_id:
                touch(marker_path(session_id, "setup"))
            lines.append(SETUP_HINT.format(where=", ".join(setup)))
        elif event.get("source") == "compact" and session_id and os.path.exists(marker_path(session_id)):
            lines.append(HINT)
    else:
        prompt = event.get("prompt", "")
        if matches(prompt):
            if once(session_id):
                lines.append(HINT)
        elif CONFIG.search(prompt) and has_setup(session_id, cwd) and once(session_id, "config"):
            lines.append(CONFIG_HINT)
    if lines:
        hint = update_hint()
        if hint:
            lines.append(hint)
        print("\n".join(lines))

if __name__ == "__main__":
    main()
