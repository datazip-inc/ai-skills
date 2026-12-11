#!/usr/bin/env python3
"""Validate every skill in the repo.

Checks, per SKILL.md:
  - frontmatter parses as YAML and has name, description, metadata.status
  - name matches the folder, is kebab-case, at most 64 chars, and is unique
  - description is at most MAX_DESC chars: it is loaded into every session, so keep it to what the
    skill does and the words that should trigger it
  - metadata.parent, when set, names an existing skill
  - a finished skill is listed in its product's .claude-plugin/plugin.json; a draft (TODO in
    description) is not, so stubs never ship
  - SKILL.md is at most MAX_LINES lines
  - stable skills have every required section

Also checks that every plugin.json skill path and marketplace.json plugin source exists, that
no link to the olake repo pins a release tag (link to master), and that a release (vX.Y.Z) in a skill
only says from which release a feature or behaviour applies: "from v1.0.0", "v1.0.0 or later",
"before v1.0.0", "older than v1.0.0". The skills never pin the release they run.
Every curl call to the OLake UI API in a skill (its Markdown or scripts) sends the X-OLAKE-AI-AGENT-NAME header,
directly or through a `-K` curl config, so OLake counts the work as agent-driven.
Every `docker run` that names an olakego/source- image on its line, or sits in a shell script that names one
outside a comment, passes `-e IS_AI_AGENT=true`.
Exits 1 on any error.
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 200
MAX_DESC = 300
OLAKE_LINK_RE = re.compile(r"github\.com/datazip-inc/olake(?:-go)?/(?:blob|tree)/(v\d+\.\d+\.\d+)/")
# A release named in a skill, not an image tag (`temporalio/server:1.32.0`).
RELEASE_RE = re.compile(r"(?<![:\w.-])v\d+\.\d+\.\d+")
# The forms that say from which release a feature applies; "before driver v1.0.0" is fine too.
SINCE_RE = re.compile(
    r"(?i)\b(?:from|since|before|below|older than|minimum|at least)\s+(?:\w+\s+){0,2}v\d+\.\d+\.\d+"
    r"|v\d+\.\d+\.\d+\s+or\s+(?:later|newer)"
)
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
STATUSES = {"stable", "experimental"}
REQUIRED_SECTIONS = [
    "When to use",
    "Inputs to collect",
    "Prerequisites",
    "Steps",
    "Verify",
    "Common errors",
    "Next",
    "Rules",
]

errors = []


def error(path, msg):
    errors.append(f"{path.relative_to(ROOT)}: {msg}")


def read_frontmatter(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        error(path, "missing frontmatter (--- ... ---) at the top of the file")
        return None, text
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        error(path, f"frontmatter is not valid YAML (quote values that contain ': '): {exc}")
        return None, text
    if not isinstance(data, dict):
        error(path, "frontmatter must be a YAML mapping")
        return None, text
    return data, text


def check_skill(path, data, text):
    name = data.get("name")
    folder = path.parent.name
    if not isinstance(name, str) or not name:
        error(path, "missing name")
    else:
        if name != folder:
            error(path, f"name '{name}' does not match folder '{folder}'")
        if not NAME_RE.match(name) or len(name) > 64:
            error(path, f"name '{name}' must be kebab-case and at most 64 chars")

    desc = data.get("description")
    if not isinstance(desc, str) or not desc.strip():
        error(path, "missing description")
    elif len(desc) > MAX_DESC:
        error(path, f"description is {len(desc)} chars, max {MAX_DESC}; keep what it does and its triggers")

    meta = data.get("metadata") or {}
    if not isinstance(meta, dict):
        error(path, "metadata must be a mapping")
        meta = {}
    status = meta.get("status")
    if status not in STATUSES:
        error(path, f"metadata.status must be one of {sorted(STATUSES)}, got {status!r}")

    lines = text.count("\n") + 1
    if lines > MAX_LINES:
        error(path, f"{lines} lines, max {MAX_LINES}; move depth into references/")

    if status == "stable":
        headings = set(re.findall(r"^## (.+?)\s*$", text, re.MULTILINE))
        for section in REQUIRED_SECTIONS:
            if section not in headings:
                error(path, f"missing required section '## {section}'")

    return name, meta.get("parent")


def is_draft(data):
    return "TODO" in str(data.get("description", ""))


def check_plugin(plugin_dir, skill_dirs, draft_dirs):
    manifest = plugin_dir / ".claude-plugin" / "plugin.json"
    try:
        listed = json.loads(manifest.read_text(encoding="utf-8")).get("skills", [])
    except (OSError, json.JSONDecodeError) as exc:
        error(manifest, f"cannot read: {exc}")
        return
    listed_dirs = set()
    for entry in listed:
        target = (plugin_dir / entry).resolve()
        if not (target / "SKILL.md").is_file():
            error(manifest, f"skills entry '{entry}' has no SKILL.md")
        listed_dirs.add(target)
    for skill_dir in skill_dirs:
        rel = "./" + str(skill_dir.relative_to(plugin_dir))
        listed_here = skill_dir.resolve() in listed_dirs
        if skill_dir in draft_dirs:
            if listed_here:
                error(manifest, f"skill '{rel}' is a draft (TODO); remove it from skills until it is written")
        elif not listed_here:
            error(manifest, f"skill '{rel}' is not listed in skills")


def check_marketplace():
    """Check the marketplace manifest and return the plugin directories it lists."""
    manifest = ROOT / ".claude-plugin" / "marketplace.json"
    if not manifest.is_file():
        return []
    try:
        plugins = json.loads(manifest.read_text(encoding="utf-8")).get("plugins", [])
    except json.JSONDecodeError as exc:
        error(manifest, f"invalid JSON: {exc}")
        return []
    listed = []
    for plugin in plugins:
        source = plugin.get("source")
        if not isinstance(source, str):
            continue
        if (ROOT / source / ".claude-plugin" / "plugin.json").is_file():
            listed.append((ROOT / source).resolve())
        else:
            error(manifest, f"plugin '{plugin.get('name')}' source '{source}' has no .claude-plugin/plugin.json")
    return listed


def check_olake_links():
    for md in sorted((ROOT / "olake-go").rglob("*.md")):
        text = md.read_text(encoding="utf-8")
        for tag in sorted(set(OLAKE_LINK_RE.findall(text))):
            error(md, f"links to olake at {tag}; link to master so it follows the latest release")


def check_releases(plugin_dirs):
    """A release in a skill says from which release a feature applies; it never pins one."""
    for plugin_dir in plugin_dirs:
        for md in sorted(plugin_dir.rglob("*.md")):
            for n, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
                found = len(RELEASE_RE.findall(OLAKE_LINK_RE.sub("", line)))
                if found > len(SINCE_RE.findall(line)):
                    error(md, f"line {n}: "
                          'names a release; only say from which release a feature applies, '
                          'e.g. "from v1.2.0" or "v1.2.0 or later"')


# A curl call to the OLake UI API: the login, or any path under /api/v1 (written out or as the <api> placeholder).
UI_API_CALL_RE = re.compile(r"\bcurl\b.*(/login\b|/api/v1/|<api>)")
AGENT_HEADER_RE = re.compile(r"(^|\s)-K\s|X-OLAKE-AI-AGENT-NAME")
OLAKE_IMAGE = "olakego/source-"
DOCKER_RUN_RE = re.compile(rf"\bdocker run\s+(-|{OLAKE_IMAGE})")


def check_agent_header(plugin_dirs):
    for plugin_dir in plugin_dirs:
        for path in sorted(plugin_dir.rglob("*")):
            if path.suffix not in (".md", ".sh") or not path.is_file():
                continue
            # Join backslash-continued lines, so a curl call split over lines is checked as one.
            lines = path.read_text(encoding="utf-8").replace("\\\n", " ").splitlines()
            script_names_olake_image = path.suffix == ".sh" and any(
                OLAKE_IMAGE in line for line in lines if not line.lstrip().startswith("#"))
            for line in lines:
                if UI_API_CALL_RE.search(line) and not AGENT_HEADER_RE.search(line):
                    error(path, f"curl to the OLake UI API without -K <olake.curl> or X-OLAKE-AI-AGENT-NAME: {line.strip()[:120]}")
                if DOCKER_RUN_RE.search(line) and (script_names_olake_image or OLAKE_IMAGE in line) and "IS_AI_AGENT=true" not in line:
                    error(path, f"OLake container without -e IS_AI_AGENT=true: {line.strip()[:120]}")


def main():
    # Plugins listed in the marketplace can sit at any depth (root/olake-dev); the glob also
    # catches a top-level plugin that is not listed yet.
    plugin_dirs = check_marketplace()
    for manifest in sorted(ROOT.glob("*/.claude-plugin/plugin.json")):
        plugin_dir = manifest.parent.parent.resolve()
        if plugin_dir not in plugin_dirs:
            plugin_dirs.append(plugin_dir)
    names = {}
    parents = []

    for plugin_dir in plugin_dirs:
        skill_files = sorted(plugin_dir.rglob("SKILL.md"))
        draft_dirs = set()
        for path in skill_files:
            data, text = read_frontmatter(path)
            if data is None:
                continue
            if is_draft(data):
                draft_dirs.add(path.parent)
            name, parent = check_skill(path, data, text)
            if name:
                if name in names:
                    error(path, f"duplicate name '{name}', also in {names[name].relative_to(ROOT)}")
                names[name] = path
            if parent:
                parents.append((path, parent))
        check_plugin(plugin_dir, [p.parent for p in skill_files], draft_dirs)

    for path, parent in parents:
        if parent not in names:
            error(path, f"metadata.parent '{parent}' is not an existing skill")

    check_olake_links()
    check_releases(plugin_dirs)
    check_agent_header(plugin_dirs)

    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} error(s)")
        return 1
    print(f"OK: {len(names)} skill(s) in {len(plugin_dirs)} plugin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
