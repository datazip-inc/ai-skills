#!/usr/bin/env python3
"""Point the agent at olake-protocol when a conversation is about OLake.

UserPromptSubmit: prints one line of context on the first OLake prompt of a session, plus the update notice
of olake-protocol's check_update.py when the skills are behind master (checked at most once a day, in the
background: a notice found shows on the first OLake prompt of the next session). A prompt with an
error or a log, about OLake or about the OLake setup in this folder, gets only the olake-troubleshoot
line instead, every time: an agent follows the first skill a hint names and often stops there. When the working
folder holds an OLake setup, it also prints one line on the first config question about it ("change the
sync mode to cdc"), which does not say "OLake".
SessionStart: when the working folder holds an OLake setup (configs, stream files, a compose file with
olakego/ images, or the block olake_init.sh writes), prints where it is. After compaction it repeats the
OLake line when the session was about OLake, since compaction can drop it from the context.
A setup made during a session is found on the next config question (checked at most once a minute).
Prints nothing otherwise. Reads no config values, only file names and the olakego/ image marker.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

OLAKE = re.compile(r"\bolake\b", re.I)
LAKE = re.compile(r"\b(iceberg|parquet|lakehouse)\b", re.I)
MOVE = re.compile(r"\b(sync\w*|replicat\w*|ingest\w*|cdc|backfill|pipeline)\b", re.I)
SOURCE = re.compile(r"\b(postgres\w*|mysql|mongo\w*|mssql|sql server|oracle|db2|kafka|s3)\b", re.I)
# Lines only OLake logs and outputs hold, so a pasted log counts as OLake without the word.
OLAKE_LOG = re.compile(r"connectionStatus|olakego/|\b_olake_\w+|Total records read|selected_streams\.json")
ERROR = re.compile(
    r"\b(errors?|fail(s|ed|ing|ure)?|fatal|exceptions?|panic|traceback|stack ?trace)\b|\"level\":\"(error|fatal)\"",
    re.I,
)
# Only used when the folder holds an OLake setup.
CONFIG = re.compile(
    r"\b(streams?|\w*streams\.json|state\.json|source\.json|destination\.json|sync[_ ]?modes?|cdc|"
    r"full[_ ]refresh|incremental|cursor\w*|normali[sz]\w*|partition\w*|catalog|namespace|"
    r"clear[- ]destination|backfill|chunk\w*|rows?|columns?|tables?)\b",
    re.I,
)

HINT = (
    "This conversation is about OLake. Load the olake-protocol skill with your skill tool first; it routes to the source, "
    "destination, UI, GitOps and Helm skills. When it names a skill that is not in your skill list, install it yourself "
    "after one question to the user, as its references/install.md says. For an error or a pasted log, load olake-troubleshoot."
)
SETUP_HINT = (
    "This folder holds an OLake setup ({where}). For questions about it (streams, sync modes, destination "
    "or catalog, state, errors), load the olake-protocol skill first; for an error, olake-troubleshoot."
)
CONFIG_HINT = (
    "This prompt is about the OLake setup in this folder. Load the olake-protocol skill first; for an "
    "error or a pasted log, load olake-troubleshoot."
)

TROUBLE_HINT = (
    "This prompt has an OLake error or log. Load the olake-troubleshoot skill with your skill tool now, before any "
    "other OLake skill. It matches the error and names the skill to load next."
)

RESCAN_SECONDS = 60
UPDATE_NOTICE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "olake-skills", "update-notice")
UPDATE_CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "olake-protocol", "scripts", "check_update.py")

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "target", "dist", "build"}
MAX_DEPTH = 2
MAX_ENTRIES = 3000
COMPOSE_RE = re.compile(r"^(docker-)?compose[\w.-]*\.ya?ml$")


def matches(prompt: str) -> bool:
    if OLAKE.search(prompt) or OLAKE_LOG.search(prompt):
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


def update_line(session_id: str) -> str:
    """On the first OLake prompt of a session: the notice an earlier background check_update.py left, shown
    once, and a new check started in the background (the script itself checks at most once a day and stays
    quiet offline). The hook never waits on the network. Empty when there is nothing to say."""
    if not once(session_id, "update") or not os.path.isfile(UPDATE_CHECK):
        return ""
    notice = ""
    try:
        with open(UPDATE_NOTICE, "r+") as f:
            notice = f.read().strip()
            f.truncate(0)
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(UPDATE_NOTICE), exist_ok=True)
        subprocess.Popen([sys.executable, UPDATE_CHECK, "--out", UPDATE_NOTICE], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass
    return notice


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
        elif event.get("source") == "compact" and session_id and (
            os.path.exists(marker_path(session_id)) or os.path.exists(marker_path(session_id, "trouble"))
        ):
            lines.append(HINT)
    else:
        prompt = event.get("prompt", "")
        if ERROR.search(prompt) and (matches(prompt) or has_setup(session_id, cwd)):
            if session_id:  # the session is about OLake: repeat the OLake line after compaction
                touch(marker_path(session_id, "trouble"))
            lines.append(TROUBLE_HINT)
        elif matches(prompt):
            if once(session_id):
                lines.append(HINT)
        elif CONFIG.search(prompt) and has_setup(session_id, cwd) and once(session_id, "config"):
            lines.append(CONFIG_HINT)
    if lines and event.get("hook_event_name") != "SessionStart":
        notice = update_line(session_id)
        if notice:
            lines.append(notice)
    if lines:
        print("\n".join(lines))

if __name__ == "__main__":
    main()
