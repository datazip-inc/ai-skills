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
Who is asking (olake-protocol references/who-is-asking.md): the first prompt about OLake in a session, even one
that does not say "OLake" (OLake's code or terms, a source with a sync step, the folder's OLake setup), is scored
from the folder and the prompt in code, and the agent gets the outcome: a developer (with the olake-dev install
question when its skills are missing), a user (then the user hints), or "ask this question first". The outcome
holds for the session; a later prompt with a developer sign switches a user to developer. In a checkout of
OLake's own code (olake-go, olake-ui, olake-helm, olake-docs, from the git remote or the repo's own files) the
person is a developer unless the prompt runs OLake for their own data, and the user hints never show there.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

OLAKE = re.compile(r"\bolake\b", re.I)
# Lines only OLake logs and outputs hold, so a pasted log counts as OLake without the word.
OLAKE_LOG = re.compile(r"olakego/|\b_olake_\w+|Total records read: \d+ \| Total bytes read|selected_streams\.json")
ERROR = re.compile(
    r"\b(errors?|fail(s|ed|ing|ure)?|fatal|exceptions?|panic|traceback|stack ?trace)\b|\"level\":\"(error|fatal)\"",
    re.I,
)
# A prompt that names OLake's own code: a GitHub link into an OLake repo, or a path that exists only in one.
OLAKE_CODE = re.compile(
    r"github\.com/datazip-inc/olake(?:-go|-ui|-helm|-docs)?/(?:pull|issues|commit|actions|blob|tree|compare)\b"
    r"|\b(?:drivers/(?:abstract|postgres|mysql|mongodb|mssql|oracle|db2|kafka|s3)/|destination/(?:iceberg|parquet)/"
    r"|olake-iceberg-java-writer|server/internal/|ui/src/modules/|worker/(?:executor|temporal|utils|constants)/|helm/olake/)",
    re.I,
)
# Who is asking: the first OLake prompt of a session is scored here, so the agent gets an outcome to follow
# (user, developer, or ask) instead of a rule to apply. The rule itself: olake-protocol references/who-is-asking.md.
DEV_TEXT = re.compile(
    r"\bPRs?\b|pull request|\bcommit(s|ted)?\b|\bbranch\b|\brebase\b|merge conflict|\bdiff\b|our code|this repo\b|"
    r"\bcode ?base\b|\b(unit|integration|functional|e2e) tests?\b|_test\.go|\bCI\b|\blint\b|client query|\bhi team\b|"
    r"customers? reports?|\bPRD\b|\bjira\b|confluence|github\.com/datazip-inc/|\bwhich repos?\b|\brepos? and files\b|"
    r"\bplan (the|a|this) (change|work|feature|fix)\b",
    re.I,
)
# The person runs OLake for their own data.
USER_OWN = re.compile(
    r"\bmy (own )?(database|db|postgres\w*|mysql|mariadb|mongo\w*|sql ?server|mssql|oracle|db2|kafka|s3|bucket|sync|"
    r"table|cluster|install\w*|setup|data|job|pipeline|source|destination|catalog|warehouse)\b|"
    r"\bour (postgres\w*|mysql|mongo\w*|database|db|data|cluster|setup|warehouse)\b|"
    r"\bi(?: am|'m)? (want|need|trying|try|plan|planning) to (set ?up|try|sync|replicate|install|run|use|evaluate|test)\b|"
    r"\bpoc\b|proof of concept|\b(set ?up|install|try|trying|evaluat\w+|testing) olake\b",
    re.I,
)
# Naming OLake as a product, outside a code checkout, is a user sign too.
OLAKE_PRODUCT = re.compile(r"\bolake\b(?!-(ui|helm|go|docs)\b)", re.I)
SOURCE = re.compile(r"\b(postgres\w*|mysql|mariadb|mongo\w*|sql ?server|mssql|oracle|db2|kafka|s3)\b", re.I)
PIPELINE = re.compile(
    r"\b(backfill\w*|cdc|change data capture|incremental|full[ _]refresh|sync\w*|replicat\w*|iceberg|parquet|discover\w*|"
    r"chunk\w*|binlog|wal|oplog|change streams?|cursor)\b",
    re.I,
)
OLAKE_TERMS = re.compile(r"clear[- ]destination|selected_streams|available_streams|olakego/|\b_olake_\w+", re.I)
# Developer work, as opposed to a question: a change, a test, a review, a commit or PR. Imperative verbs count only
# at the start of a sentence, so "why is the timezone changed?" stays a question.
DEV_WORK = re.compile(
    r"(?:^|[.!?\n:]\s*)(?:please\s+|can you\s+|could you\s+|let'?s\s+)?(fix|add|implement|change|update|remove|rename|"
    r"refactor|increase|decrease|bump|upgrade|write|create|make|review|debug|patch|commit|push|raise|open|test|redeploy|deploy|"
    r"port|migrate|support)\b|\bPRs?\b|pull request|\bfix (it|this|the|that)\b|\b(e2e|end to end)\b|\btest my\b",
    re.I,
)
# A problem report or a request, as opposed to a plain question: a user and a developer need different next steps
# only for these, so only these are worth asking about when it is unclear who is asking.
PROBLEM = re.compile(
    r"\bwhy\b|\b(wrong|missing|duplicat\w*|stale|stuck|slow\w*|hang\w*|lost|losing|broken|crash\w*|not working|"
    r"doesn'?t work|does not work|getting changed|changes?|changed|shift\w*|mismatch\w*|differ\w*|incorrect|empty|"
    r"errors?|fail\w*|fatal|exceptions?|panic)\b",
    re.I,
)
# "2M rows change per day, how much memory?" is a plain question (olake-memory-sizing), not a change to make.
SIZING = re.compile(r"\bram\b|\b(much|gb of) memory\b|\bmemory (limit|needed|do i need)\b|\b(machine|instance|container) (size|type)\b|\bhow many threads\b", re.I)
ANSWER_USER = re.compile(r"^\W*using olake\b", re.I)
ANSWER_DEV = re.compile(r"^\W*changing olake'?s?( own)? code\b", re.I)
# Only used when the folder holds an OLake setup.
CONFIG = re.compile(
    r"\b(streams?|\w*streams\.json|state\.json|source\.json|destination\.json|sync[_ ]?modes?|cdc|"
    r"full[_ ]refresh|incremental|cursor\w*|normali[sz]\w*|partition\w*|catalog|namespace|"
    r"clear[- ]destination|backfill|chunk\w*|rows?|columns?|tables?)\b",
    re.I,
)

WHO = (
    "First decide whether the person uses OLake or changes OLake's own code, as references/who-is-asking.md of "
    "the olake-protocol skill says; when unsure, ask with your question tool and wait (no question tool: ask only that, as "
    "your whole reply, and stop)."
)
HINT = (
    "This conversation is about OLake. Load the olake-protocol skill with your skill tool first; it routes to the source, "
    "destination, UI, GitOps and Helm skills. For an error or a pasted log, load olake-troubleshoot. " + WHO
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
    "other OLake skill. It matches the error and names the skill to load next. " + WHO
)
CHECKOUT_HINT = (
    "This folder is a checkout of OLake's own code ({repo}), so the person is most likely a developer of OLake, unless a "
    "prompt runs OLake for their own data. Answer questions from the code; change code, tests or PRs only when asked. "
    + WHO
)
DEV_OUTCOME = (
    "Who is asking: a developer of OLake ({reason}). In a checkout of OLake's code, answer questions from the code; "
    "elsewhere, answer from the OLake skills first, and read OLake's code only from a checkout the person names, never "
    "searching the disk for one. Change code, write tests, "
    "commit or open a PR only when asked, and never offer a PR or a branch for a plain question. Developer work (a change, "
    "a fix, a bug to trace, tests) starts with the olake-develop skill; battle-testing a made change is the "
    "olake-test-change skill; a commit or a PR for a finished "
    "change is the olake-pr skill; reviewing a pull request is the olake-review skill; a red CI check on a PR is the "
    "olake-ci-triage skill; a security "
    "finding or a dependency or Go upgrade is the olake-vuln-fix skill. Never run the big test suites CI runs on the PR (integration, compatibility, "
    "full-stack Docker-in-Docker, performance) unless the user asks for it: read their results on the PR. Do not load the user skills "
    "(olake-protocol, olake-troubleshoot) for this."
)
INSTALL_LINE = (
    "IMPORTANT, before reading any file or starting this developer work: check your skill list for olake-develop. If it "
    "is not there, the olake-dev plugin is missing: ask with your question tool \"Install the olake-dev skills for working "
    "on OLake's code?\" (\"Install\" or \"Not now\") and wait for the answer (no question tool: ask only that, as your "
    "whole reply, and stop); on Install, follow section 4 of references/who-is-asking.md of the olake-protocol skill."
)
QUESTION_OUTCOME = (
    "Who is asking: not known, and this is a plain question whose answer is the same for a user and a developer. "
    "Answer it from the OLake skills, without asking who they are; do not offer a code change, a branch or a PR, and do "
    "not start setting anything up."
)
USER_OUTCOME = (
    "Who is asking: an OLake user ({reason}). Answer as for a user, with the OLake skills; do not ask whether they "
    "change OLake's code, and never offer a code change, a branch or a PR."
)
ASK_OUTCOME = (
    "Who is asking: not sure ({reason}). IMPORTANT, before loading any skill, reading any file or answering: ask with "
    "your question tool \"Are you using OLake, or changing OLake's own code?\" with the options \"Using OLake\" (trying "
    "it, setting it up or running it for my data) and \"Changing OLake's code\" (a fix, a feature, a test or a PR), and "
    "wait for the answer (no question tool: ask only that, as your whole reply, and stop)."
)
# A checkout of OLake's own code: the repo name in a git remote URL ...
CODE_REMOTE = re.compile(r"^\s*url\s*=\s*\S*?[:/]([\w.-]+)/(olake-go|olake|olake-ui|olake-helm|olake-docs)(?:\.git)?/?\s*$", re.M)
# ... with the owner datazip-inc, or, for a fork, the repo's own file at the checkout root.
CODE_MARKERS = {
    "olake-go": ("go.mod", "module github.com/datazip-inc/olake"),
    "olake": ("go.mod", "module github.com/datazip-inc/olake"),
    "olake-ui": ("server/go.mod", "github.com/datazip-inc/olake-ui"),
    "olake-helm": ("helm/olake/Chart.yaml", "name: olake"),
    "olake-docs": ("docusaurus.config.js", "olake"),
}

RESCAN_SECONDS = 60
UPDATE_NOTICE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "olake-skills", "update-notice")
UPDATE_CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "olake-protocol", "scripts", "check_update.py")

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "target", "dist", "build"}
MAX_DEPTH = 2
MAX_ENTRIES = 3000
COMPOSE_RE = re.compile(r"^(docker-)?compose[\w.-]*\.ya?ml$")


def git_root(cwd: str) -> str:
    """The nearest folder at or above cwd that holds .git (a folder, or a file in a worktree)."""
    path = os.path.abspath(cwd or ".")
    for _ in range(12):
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return ""


def git_config(root: str) -> str:
    """Text of the repo's git config; a worktree's .git file points at its git dir, whose commondir holds it."""
    dot_git = os.path.join(root, ".git")
    git_dir = dot_git
    if os.path.isfile(dot_git):
        try:
            with open(dot_git, encoding="utf-8") as f:
                git_dir = f.read().split("gitdir:", 1)[1].strip()
        except (OSError, IndexError):
            return ""
        git_dir = os.path.normpath(os.path.join(root, git_dir))
        try:
            with open(os.path.join(git_dir, "commondir"), encoding="utf-8") as f:
                git_dir = os.path.normpath(os.path.join(git_dir, f.read().strip()))
        except OSError:
            pass
    try:
        with open(os.path.join(git_dir, "config"), encoding="utf-8", errors="ignore") as f:
            return f.read(100_000)
    except OSError:
        return ""


def code_checkout(cwd: str) -> str:
    """The OLake repo whose code checkout (or worktree, or fork) holds cwd, else ''."""
    root = git_root(cwd)
    if not root:
        return ""
    for owner, repo in CODE_REMOTE.findall(git_config(root)):
        marker, text = CODE_MARKERS[repo]
        if owner.lower() == "datazip-inc" or file_has(os.path.join(root, marker), text):
            return "olake-go" if repo == "olake" else repo
    return ""


def related(prompt: str, setup: bool) -> bool:
    """The prompt is about OLake even when it does not say so: OLake's code or terms, a source and a sync step,
    or a developer sign about a sync, or the folder holds an OLake setup."""
    return bool(
        matches(prompt) or OLAKE_CODE.search(prompt) or OLAKE_TERMS.search(prompt) or setup
        or (PIPELINE.search(prompt) and (SOURCE.search(prompt) or DEV_TEXT.search(prompt)))
    )


def decide(prompt: str, checkout: str, setup: bool, cwd: str):
    """(outcome, reason) for the first OLake prompt of a session: user, developer or ask."""
    if ANSWER_DEV.search(prompt):
        return "developer", "they said so"
    if ANSWER_USER.search(prompt):
        return "user", "they said so"
    if checkout:
        if USER_OWN.search(prompt) and not (OLAKE_CODE.search(prompt) or DEV_TEXT.search(prompt)):
            return "user", "the prompt runs OLake for their own data"
        return "developer", f"the folder is a checkout of {checkout}"
    if OLAKE_CODE.search(prompt) or DEV_TEXT.search(prompt):
        return "developer", "the prompt names OLake's code or a developer step"
    if USER_OWN.search(prompt) or OLAKE_PRODUCT.search(prompt):
        return "user", "the prompt is about their own use of OLake"
    if setup:
        return "user", "the folder holds their OLake setup"
    return "ask", "nothing in the prompt or the folder shows which"


def who_state(session_id: str) -> str:
    try:
        with open(marker_path(session_id, "who"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def set_who(session_id: str, outcome: str) -> None:
    if not session_id:
        return
    try:
        with open(marker_path(session_id, "who"), "w", encoding="utf-8") as f:
            f.write(outcome)
    except OSError:
        pass


def matches(prompt: str) -> bool:
    return bool(OLAKE.search(prompt) or OLAKE_LOG.search(prompt))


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


def prompt_lines(prompt: str, session_id: str, cwd: str, checkout: str) -> list:
    """The context lines for one prompt: the who-is-asking outcome on the first OLake prompt of a session (and on a
    later one that brings a developer sign), then the user hints for a user."""
    setup = (not checkout) and has_setup(session_id, cwd)
    who = who_state(session_id)
    out = []
    if not who or ANSWER_USER.search(prompt) or ANSWER_DEV.search(prompt):
        if not related(prompt, setup) and not checkout and not (ANSWER_USER.search(prompt) or ANSWER_DEV.search(prompt)):
            return out
        who, reason = decide(prompt, checkout, setup, cwd)
        if who == "ask" and not DEV_WORK.search(prompt) and (SIZING.search(prompt) or not PROBLEM.search(prompt)):
            # Nothing to decide yet: answer the question; a later problem or request decides.
            return [QUESTION_OUTCOME]
        set_who(session_id, who)
        if session_id:  # the session is about OLake: repeat the OLake line after compaction
            touch(marker_path(session_id, "trouble"))
        out.append({"developer": DEV_OUTCOME, "user": USER_OUTCOME, "ask": ASK_OUTCOME}[who].format(reason=reason))
        if who == "developer" and DEV_WORK.search(prompt) and once(session_id, "install"):
            out.insert(0, INSTALL_LINE)
        if who != "user":
            return out
    elif who != "developer" and (OLAKE_CODE.search(prompt) or DEV_TEXT.search(prompt)) and related(prompt, setup):
        set_who(session_id, "developer")
        out = [DEV_OUTCOME.format(reason="the prompt names OLake's code or a developer step")]
        if DEV_WORK.search(prompt) and once(session_id, "install"):
            out.insert(0, INSTALL_LINE)
        return out
    elif who == "developer" and DEV_WORK.search(prompt) and once(session_id, "install"):
        return [INSTALL_LINE]
    if who != "user" or checkout:
        return out
    if ERROR.search(prompt) and (matches(prompt) or setup):
        out.append(TROUBLE_HINT)
    elif matches(prompt) and once(session_id):
        out.append(HINT)
    elif CONFIG.search(prompt) and setup and once(session_id, "config"):
        out.append(CONFIG_HINT)
    return out


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return
    session_id = event.get("session_id", "")
    cwd = event.get("cwd") or os.getcwd()
    lines = []
    checkout = code_checkout(cwd)
    if checkout and event.get("hook_event_name") == "SessionStart":
        # OLake's own code: never the user hints. Said at session start and after compaction.
        lines.append(CHECKOUT_HINT.format(repo=checkout))
    elif event.get("hook_event_name") == "SessionStart":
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
        lines += prompt_lines(prompt, session_id, cwd, checkout)
    if lines and event.get("hook_event_name") != "SessionStart":
        notice = update_line(session_id)
        if notice:
            lines.append(notice)
    if lines:
        print("\n".join(lines))

if __name__ == "__main__":
    main()
