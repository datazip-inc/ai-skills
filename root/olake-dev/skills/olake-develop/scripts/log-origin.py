#!/usr/bin/env python3
"""Point an OLake log at the code that wrote it.

Reads log files, a folder, or the log bundle the OLake UI downloads (.tar or .tar.gz), and prints:
  - the first error lines of each file, with the component that wrote them and any stack frames,
  - the versions the log names (driver version and image, UI image, worker image),
  - the static fragments of each error message, and with --repo, where each fragment is in the code.

Usage:
  log-origin.py <log|folder|bundle.tar.gz> [...] [--repo olake=<path>[@<ref>]] [--repo olake-ui=<path>[@<ref>]]
                [--repo olake-helm=<path>[@<ref>]] [--max-errors N]

<ref> is the git ref to search, normally the release tag the user runs (vX.Y.Z). Without it the working
tree is searched. Nothing is changed in the repos: it runs `git grep` only.
"""

import argparse
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
ERROR_RE = re.compile(r"\b(error|fatal|panic)\b", re.IGNORECASE)
VERSION_RES = [
    ("driver", re.compile(r"R+u+n+i+n+g OLake (?:sync|discover)? ?with version:? *([\w.+\-]+)", re.IGNORECASE)),
    ("driver image", re.compile(r"(olakego/source-[a-z0-9]+:[\w.\-]+)")),
    ("ui", re.compile(r"App version:? *\"?([\w.\-]+)", re.IGNORECASE)),
    ("ui image", re.compile(r"(olakego/ui:[\w.\-]+)")),
    ("worker image", re.compile(r"(olakego/(?:ui|k8s)-worker:[\w.\-]+)")),
]
FRAME_RE = re.compile(r"((?:drivers|destination|protocol|types|utils|pkg|constants|server|worker|io/debezium|io/olake)"
                      r"/[\w/.\-]+\.(?:go|java)(?::\d+)?)")
JAVA_PREFIX_RE = re.compile(r"Iceberg\[\d+\]")
VARIABLE_RE = re.compile(r"\"[^\"]*\"|'[^']*'|`[^`]*`|\[[^\]]*\]|\{[^}]*\}|\([^)]*\)|"
                         r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b|\b0x[0-9a-f]+\b|\S*[/\\]\S+|\S*\d\S*")
STAGE_LOGS = ("spec", "check", "check-source", "check-destination", "discover", "sync", "clear-destination")
GREP_GLOBS = ["*.go", "*.java", "*.ts", "*.tsx", "*.yaml", "*.tpl"]
MAX_LINE = 300
MAX_HITS = 5
MAX_FRAMES = 6


def component_of(name, line):
    if JAVA_PREFIX_RE.search(line):
        return "iceberg-java-writer (olake)"
    if name.endswith("worker.log") or "/worker/" in name:
        return "worker (olake-helm)"
    if "olake.log" in name or "/sync_" in name or "connector-" in name or Path(name).stem in STAGE_LOGS:
        return "driver (olake)"
    if "olake-ui" in name or "server" in name:
        return "ui server (olake-ui)"
    return "unknown: name the component from the file the user took it from"


def message_of(line):
    """The message and level of a JSON log line ({"level","time","message"}), else the line itself."""
    line = ANSI_RE.sub("", line).strip()
    if line.startswith("{"):
        try:
            data = json.loads(line)
        except ValueError:
            return line, ""
        msg = data.get("message", data.get("msg", line))
        return (msg if isinstance(msg, str) else json.dumps(msg)), str(data.get("level", ""))
    return line, ""


def fragments(message):
    """Static parts of an error message: the pieces of an `a: b: c` wrap chain with the variable
    values (quoted text, numbers, paths, IDs, JSON) taken out. Each is a candidate for git grep -F."""
    out = []
    for part in re.split(r":\s+", message):
        part = JAVA_PREFIX_RE.sub("", part)
        part = re.sub(r"^\s*(?:\d{4}-\d\d-\d\d\S*\s+)?(?:ERROR|FATAL|ERR|FTL|WARN|INFO)\s+", "", part)
        for piece in VARIABLE_RE.split(part):
            piece = re.sub(r"\s+", " ", piece).strip(" .,;=-")
            if len(piece) >= 12 and " " in piece and piece not in out:
                out.append(piece)
    return out


def read_sources(paths):
    """Yield (name, lines) for every log in the given files, folders and tar bundles."""
    for arg in paths:
        path = Path(arg)
        if path.is_dir():
            for f in sorted(p for p in path.rglob("*") if p.is_file() and p.suffix in (".log", ".txt", "")):
                yield str(f), f.read_text(encoding="utf-8", errors="replace").splitlines()
        elif tarfile.is_tarfile(path):
            with tarfile.open(path) as tar:
                for member in tar.getmembers():
                    if member.isfile() and ("log" in member.name or member.name.endswith(".txt")):
                        data = tar.extractfile(member).read().decode("utf-8", "replace")
                        yield f"{path.name}:{member.name}", data.splitlines()
        else:
            yield str(path), path.read_text(encoding="utf-8", errors="replace").splitlines()


def grep(repo, path, ref, fragment):
    cmd = ["git", "-C", path, "grep", "-n", "-I", "-F", "-e", fragment]
    if ref:
        cmd.append(ref)
    cmd += ["--", *GREP_GLOBS]
    result = subprocess.run(cmd, capture_output=True, text=True)
    hits = [h for h in result.stdout.splitlines() if "_test." not in h and "/tests/" not in h]
    return [f"{repo}:{h[len(ref) + 1:] if ref else h}"[:MAX_LINE] for h in hits]


def parse_repos(values):
    repos = []
    for value in values or []:
        name, _, rest = value.partition("=")
        path, _, ref = rest.partition("@")
        if not name or not Path(path).is_dir():
            sys.exit(f"--repo {value}: expected <name>=<existing path>[@<ref>]")
        if ref and subprocess.run(["git", "-C", path, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                                  capture_output=True).returncode != 0:
            print(f"note: {ref} not found in {path}; run git -C {path} fetch --tags origin, or pass another ref."
                  " Searching the working tree instead.")
            ref = ""
        repos.append((name, path, ref))
    return repos


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("logs", nargs="+")
    parser.add_argument("--repo", action="append", help="<name>=<path>[@<ref>], repeatable")
    parser.add_argument("--max-errors", type=int, default=3, help="first error lines to show per file (default 3)")
    args = parser.parse_args()
    repos = parse_repos(args.repo)

    versions = {}
    all_fragments = []
    for name, lines in read_sources(args.logs):
        errors, frames = [], []
        for raw in lines:
            message, level = message_of(raw)
            for label, regex in VERSION_RES:
                match = regex.search(raw)
                if match:
                    versions.setdefault(label, set()).add(match.group(1))
            is_error = level.lower() in ("error", "fatal", "panic") or (not level and ERROR_RE.search(message))
            if is_error and len(errors) < args.max_errors:
                errors.append((component_of(name, message), message))
            if errors and len(frames) < MAX_FRAMES:
                frames += [f for f in FRAME_RE.findall(message) if f not in frames]
        if not errors:
            continue
        print(f"== {name}")
        for component, message in errors:
            print(f"  [{component}] {message[:MAX_LINE]}")
            all_fragments += [f for f in fragments(message) if f not in all_fragments]
        for frame in frames[:MAX_FRAMES]:
            print(f"  frame: {frame}")

    print("== versions named in the log")
    for label, found in sorted(versions.items()):
        print(f"  {label}: {', '.join(sorted(found))}")
    if not versions:
        print("  none: ask the user for the driver version, the UI image and the worker image")

    print("== error fragments (static text, for git grep -F)")
    for fragment in all_fragments or ["(none)"]:
        print(f"  {fragment}")
        for name, path, ref in repos:
            for hit in grep(name, path, ref, fragment)[:MAX_HITS]:
                print(f"    {hit}")
    if all_fragments and not repos:
        print("Next: rerun with --repo <name>=<path>@<release tag> to find each fragment in the code.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
