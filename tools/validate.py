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
`npx skills add` finds every plugin.json skill (in the plugin's skills/ folder or a skills.sh.json path), that
no link to the olake repo pins a release tag (link to master), and that a release (vX.Y.Z) in a skill
only says from which release a feature or behaviour applies: "from v1.0.0", "v1.0.0 or later",
"before v1.0.0", "older than v1.0.0". The skills never pin the release they run.
Every curl call to the OLake UI API in a skill (its Markdown or scripts) sends the X-OLAKE-AI-AGENT-NAME header,
directly or through a `-K` curl config, so OLake counts the work as agent-driven.
Every `docker run` that names an olakego/source- image on its line, or sits in a shell script that names one
outside a comment, passes `-e IS_AI_AGENT=true`.
Every plugin.json has a MAJOR.MINOR.PATCH `version`, and marketplace.json sets none. With --base <ref>
(CI passes the PR's base branch), a plugin whose files changed since <ref> must have a higher version.
Codex: every plugin has a .codex-plugin/plugin.json with the same name (its folder) and version as its
Claude manifest, the interface fields the plugin directory needs, ./ paths that exist and default prompts
within its limits; .agents/plugins/marketplace.json lists the same plugins as the Claude marketplace, each
with policy and category; and no skill description has < or > (Codex rejects them).
Exits 1 on any error.
"""

import json
import posixpath
import re
import subprocess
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
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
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
    elif "<" in desc or ">" in desc:
        error(path, "description has < or >; Codex rejects the skill, write 'my database' and not '<database>'")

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


def npx_search_dirs():
    """The skills.sh.json paths, or None when the file is malformed (reported here)."""
    config = ROOT / "skills.sh.json"
    if not config.is_file():
        return set()
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        error(config, f"invalid JSON: {exc}")
        return None
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, list):
        error(config, 'expected {"paths": ["./<folder>", ...]}')
        return None
    dirs = set()
    for path in paths:
        norm = posixpath.normpath(path) if isinstance(path, str) else ""
        inside = isinstance(path, str) and path.startswith("./") and norm not in (".", "..") and not norm.startswith("../")
        if not inside:
            error(config, f"path {path!r} is not a ./ folder inside the repo, so `npx skills add` skips it")
            continue
        dirs.add((ROOT / norm).resolve())
    return dirs


def npx_finds(skill_dir, plugin_skills, npx_dirs):
    """Whether `npx skills add` installs a skill folder: it searches a marketplace plugin's skills/ folder
    one level deep and each skills.sh.json path three levels deep."""
    if skill_dir.parent == plugin_skills:
        return True
    return any(d in skill_dir.parents and len(skill_dir.relative_to(d).parts) <= 3 for d in npx_dirs)


def check_plugin(plugin_dir, skill_dirs, draft_dirs, npx_dirs, in_marketplace):
    manifest = plugin_dir / ".claude-plugin" / "plugin.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        error(manifest, f"cannot read: {exc}")
        return
    listed = data.get("skills", [])
    # Claude Code updates a plugin only when this version changes: every change to the plugin bumps it
    # (check_version_bumps enforces that against the base branch).
    if not SEMVER_RE.match(str(data.get("version", ""))):
        error(manifest, "\"version\" must be set as MAJOR.MINOR.PATCH, e.g. \"0.1.0\"")
    listed_dirs = set()
    plugin_skills = (plugin_dir / "skills").resolve() if in_marketplace else None
    for entry in listed:
        target = (plugin_dir / entry).resolve()
        if not (target / "SKILL.md").is_file():
            error(manifest, f"skills entry '{entry}' has no SKILL.md")
        if in_marketplace and npx_dirs is not None and not npx_finds(target, plugin_skills, npx_dirs):
            error(manifest, f"`npx skills add` does not find '{entry}': add \"./{target.parent.relative_to(ROOT)}\" to skills.sh.json paths")
        listed_dirs.add(target)
    for skill_dir in skill_dirs:
        rel = "./" + str(skill_dir.relative_to(plugin_dir))
        listed_here = skill_dir.resolve() in listed_dirs
        if skill_dir in draft_dirs:
            if listed_here:
                error(manifest, f"skill '{rel}' is a draft (TODO); remove it from skills until it is written")
            elif npx_dirs is not None and npx_finds(skill_dir.resolve(), plugin_skills, npx_dirs):
                error(manifest, f"draft skill '{rel}' ships anyway: `npx skills add` installs it from its folder")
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
        if "version" in plugin:
            # plugin.json wins without a warning when both are set, so a second copy only drifts.
            error(manifest, f"plugin '{plugin.get('name')}': set \"version\" in its plugin.json only, not here")
        source = plugin.get("source")
        if not isinstance(source, str):
            continue
        if not source.startswith("./"):
            error(manifest, f"plugin '{plugin.get('name')}' source '{source}' does not start with ./, so `npx skills add` skips it")
        if (ROOT / source / ".claude-plugin" / "plugin.json").is_file():
            listed.append((ROOT / source).resolve())
        else:
            error(manifest, f"plugin '{plugin.get('name')}' source '{source}' has no .claude-plugin/plugin.json")
    return listed


CODEX_INTERFACE_REQUIRED = ["displayName", "shortDescription", "longDescription", "developerName", "category",
                            "websiteURL", "supportURL", "privacyPolicyURL", "composerIcon", "logo"]
# Lengths the Codex plugin directory accepts.
CODEX_MAX = {"displayName": 30, "shortDescription": 30, "longDescription": 4000, "developerName": 80}
CODEX_POLICY = {"installation": {"NOT_AVAILABLE", "AVAILABLE", "INSTALLED_BY_DEFAULT"},
                "authentication": {"ON_INSTALL", "ON_USE"}}


def check_codex_plugin(plugin_dir):
    """The Codex manifest matches the Claude one and has what the Codex plugin directory checks."""
    manifest = plugin_dir / ".codex-plugin" / "plugin.json"
    if not manifest.is_file():
        error(plugin_dir / ".claude-plugin" / "plugin.json", "no .codex-plugin/plugin.json next to it, so Codex cannot install the plugin")
        return
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        claude = json.loads((plugin_dir / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        error(manifest, f"cannot read: {exc}")
        return
    if data.get("name") != plugin_dir.name:
        error(manifest, f"name {data.get('name')!r} must match the folder '{plugin_dir.name}'")
    if data.get("name") != claude.get("name"):
        error(manifest, f"name {data.get('name')!r} differs from .claude-plugin/plugin.json {claude.get('name')!r}")
    if data.get("version") != claude.get("version"):
        error(manifest, f"version {data.get('version')!r} must equal .claude-plugin/plugin.json {claude.get('version')!r}")
    for key in ("description", "author"):
        if not data.get(key):
            error(manifest, f"missing \"{key}\"")
    if data.get("skills") != "./skills/":
        error(manifest, '"skills" must be "./skills/": Codex finds skills only at skills/<name>/SKILL.md')
    nested = sorted(p for p in (plugin_dir / "skills").glob("*/*/**/SKILL.md"))
    for path in nested:
        error(path, "skill is nested below skills/<name>/; Codex does not find it")
    interface = data.get("interface")
    if not isinstance(interface, dict):
        error(manifest, 'missing "interface"')
        return
    for key in CODEX_INTERFACE_REQUIRED:
        if not interface.get(key):
            error(manifest, f'missing "interface.{key}"')
    for key, limit in CODEX_MAX.items():
        if len(str(interface.get(key, ""))) > limit:
            error(manifest, f'"interface.{key}" is longer than {limit} chars')
    if not isinstance(interface.get("capabilities", []), list):
        error(manifest, '"interface.capabilities" must be a list (use [] for none)')
    prompts = interface.get("defaultPrompt", [])
    if len(prompts) > 3:
        error(manifest, '"interface.defaultPrompt" has more than 3 prompts; Codex ignores the rest')
    for prompt in prompts:
        if len(prompt) > 128:
            error(manifest, f"default prompt is longer than 128 chars: {prompt[:40]}...")
    for key, value in [("composerIcon", interface.get("composerIcon")), ("logo", interface.get("logo"))] + [
            ("screenshots", s) for s in interface.get("screenshots", [])]:
        if not isinstance(value, str):
            continue
        if not value.startswith("./"):
            error(manifest, f'"interface.{key}" path {value!r} must start with ./')
        elif not (plugin_dir / value).is_file():
            error(manifest, f'"interface.{key}" file {value} does not exist')


def check_codex_marketplace(claude_dirs):
    """.agents/plugins/marketplace.json lists the plugins of .claude-plugin/marketplace.json."""
    manifest = ROOT / ".agents" / "plugins" / "marketplace.json"
    if not manifest.is_file():
        if claude_dirs:
            error(manifest, "missing: Codex needs it to add this repo as a marketplace")
        return
    try:
        plugins = json.loads(manifest.read_text(encoding="utf-8")).get("plugins", [])
    except json.JSONDecodeError as exc:
        error(manifest, f"invalid JSON: {exc}")
        return
    listed = set()
    for plugin in plugins:
        name = plugin.get("name")
        source = plugin.get("source") or {}
        path = source.get("path") if isinstance(source, dict) else source
        if not isinstance(path, str) or not path.startswith("./"):
            error(manifest, f"plugin '{name}': source path {path!r} must start with ./")
            continue
        target = (ROOT / path).resolve()
        if not (target / ".codex-plugin" / "plugin.json").is_file():
            error(manifest, f"plugin '{name}': {path} has no .codex-plugin/plugin.json")
        elif target.name != name:
            error(manifest, f"plugin '{name}': name must match the folder of {path}")
        listed.add(target)
        policy = plugin.get("policy") or {}
        for key, allowed in CODEX_POLICY.items():
            if policy.get(key) not in allowed:
                error(manifest, f"plugin '{name}': policy.{key} must be one of {sorted(allowed)}")
        if not plugin.get("category"):
            error(manifest, f"plugin '{name}': missing category")
    for plugin_dir in claude_dirs:
        if plugin_dir not in listed:
            error(manifest, f"plugin {plugin_dir.relative_to(ROOT)} is in .claude-plugin/marketplace.json but not here")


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


# A curl call to the OLake UI API: the login, or any path under /api/v1 or /internal (written out or as the <api> placeholder).
UI_API_CALL_RE = re.compile(r"\bcurl\b.*(/login\b|/api/v1/|/internal/|<api>)")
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


def semver(text):
    return tuple(int(x) for x in text.split(".")) if SEMVER_RE.match(text or "") else None


def check_version_bumps(plugin_dirs, base):
    """A plugin whose files differ from base must have a higher version than base: Claude Code does not
    update a plugin whose version stayed the same, so its users would keep the old files."""
    def git(*args):
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)

    if git("rev-parse", "--verify", "--quiet", base).returncode != 0:
        error(ROOT, f"--base {base} is not a git ref (CI needs fetch-depth: 0)")
        return
    # Compare with where this branch left base, so commits that landed on base since then do not count
    # as this branch's changes; the working tree is included, so a local run sees uncommitted edits.
    fork = git("merge-base", base, "HEAD").stdout.strip()
    if not fork:
        error(ROOT, f"no common commit with --base {base} (CI needs fetch-depth: 0)")
        return
    changed = git("diff", "--name-only", fork).stdout.split()
    for plugin_dir in plugin_dirs:
        rel = plugin_dir.relative_to(ROOT).as_posix()
        manifest = f"{rel}/.claude-plugin/plugin.json"
        if not any(path.startswith(rel + "/") for path in changed):
            continue
        before = git("show", f"{fork}:{manifest}")
        if before.returncode != 0:
            continue  # a new plugin
        try:
            old = semver(str(json.loads(before.stdout).get("version", "")))
            new = semver(str(json.loads((ROOT / manifest).read_text()).get("version", "")))
        except json.JSONDecodeError:
            continue  # reported by check_plugin
        if old and new and new <= old:
            error(ROOT / manifest, f"files of {rel} changed since {base}: bump \"version\" above {'.'.join(map(str, old))}")


def main():
    base = None
    if len(sys.argv) == 3 and sys.argv[1] == "--base":
        base = sys.argv[2]
    elif len(sys.argv) != 1:
        print("usage: validate.py [--base <git ref>]   (--base: check that changed plugins bump their version)")
        return 2
    # Plugins listed in the marketplace can sit at any depth (root/olake-dev); the glob also
    # catches a top-level plugin that is not listed yet.
    plugin_dirs = check_marketplace()
    marketplace_dirs = set(plugin_dirs)
    for manifest in sorted(ROOT.glob("*/.claude-plugin/plugin.json")):
        plugin_dir = manifest.parent.parent.resolve()
        if plugin_dir not in plugin_dirs:
            plugin_dirs.append(plugin_dir)
    names = {}
    parents = []
    npx_dirs = npx_search_dirs()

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
        check_plugin(plugin_dir, [p.parent for p in skill_files], draft_dirs, npx_dirs, plugin_dir in marketplace_dirs)

    for path, parent in parents:
        if parent not in names:
            error(path, f"metadata.parent '{parent}' is not an existing skill")

    for plugin_dir in plugin_dirs:
        check_codex_plugin(plugin_dir)
    check_codex_marketplace(marketplace_dirs)

    check_olake_links()
    check_releases(plugin_dirs)
    check_agent_header(plugin_dirs)
    if base:
        check_version_bumps(plugin_dirs, base)

    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} error(s)")
        return 1
    print(f"OK: {len(names)} skill(s) in {len(plugin_dirs)} plugin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
