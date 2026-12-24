#!/usr/bin/env python3
"""Check that the code paths the olake-develop references name still exist in the OLake repos.

The references of olake-develop and olake-test-change list files in olake-go, olake-ui, olake-helm
and olake-docs by path. A refactor that moves or renames a file leaves a row pointing at nothing; this
finds those rows. Every `code span` that looks like a path is looked up in the repos' base branches
(staging; master for olake-docs) and in this repo. A path given relative to a subfolder (for example
`server/internal/...` or `features/jobs/...`) counts as found when some file ends with it.

Usage:
  check_code_refs.py                                   # clones each repo's base branch (no blobs) to a temp dir
  check_code_refs.py --repo olake-go=../olake ...      # or reads an existing checkout's origin/<base>

Exits 1 when a path is found in no repo, printing file:line and the path.
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "root/olake-dev/skills"
FILES = [f"olake-develop/references/{name}" for name in ("change-types.md", "contracts.md", "develop.md", "docs-map.md")] + [
    f"olake-test-change/references/{name}" for name in ("battle-script.md", "compatibility-olake.md", "compatibility-ui.md")] + [
    f"olake-review/references/{name}" for name in ("review-olake.md", "review-ui.md", "review-helm.md")] + [
    "olake-vuln-fix/references/pins.md"]
REPOS = {"olake-go": "staging", "olake-ui": "staging", "olake-helm": "staging", "olake-docs": "master"}
CODE_RE = re.compile(r"`([^`\s]+)`")
PATH_RE = re.compile(r"^[\w.-]+(/[\w.-]*)+/?$")
# Not repo paths: git refs, GitHub names, placeholders.
SKIP_RE = re.compile(r"^(origin/|datazip-inc/|\./|~|/|https?:)|[<>*{}]|X\.Y\.Z")


def tree(repo_dir: Path, ref: str) -> set:
    """Every file and folder path at ref, folders with a trailing slash."""
    out = subprocess.run(["git", "-C", str(repo_dir), "ls-tree", "-r", "--name-only", ref],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    paths = set()
    for f in filter(None, out):
        paths.add(f)
        parts = f.split("/")
        for i in range(1, len(parts)):
            paths.add("/".join(parts[:i]) + "/")
    return paths


def clone(name: str, base: str, into: Path) -> Path:
    dest = into / name
    subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1", "--branch", base,
                    f"https://github.com/datazip-inc/{name}.git", str(dest)], check=True)
    return dest


def found(path: str, trees: list) -> bool:
    want = (path.rstrip("/"), path.rstrip("/") + "/")
    for paths in trees:
        if want[0] in paths or want[1] in paths:
            return True
        if any(p.endswith("/" + want[0]) or p.endswith("/" + want[1]) for p in paths):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", action="append", default=[], help="<name>=<checkout>: read origin/<base> there")
    args = parser.parse_args()
    local = dict(r.split("=", 1) for r in args.repo)
    trees = [tree(ROOT, "HEAD")]
    with tempfile.TemporaryDirectory() as tmp:
        for name, base in REPOS.items():
            if name in local:
                subprocess.run(["git", "-C", local[name], "fetch", "-q", "origin", base], check=True)
                trees.append(tree(Path(local[name]), f"origin/{base}"))
            else:
                trees.append(tree(clone(name, base, Path(tmp)), "HEAD"))
    missing = []
    for name in FILES:
        for n, line in enumerate((SKILLS / name).read_text(encoding="utf-8").splitlines(), 1):
            for span in CODE_RE.findall(line):
                if PATH_RE.match(span) and not SKIP_RE.search(span) and not found(span, trees):
                    missing.append(f"{SKILLS.relative_to(ROOT) / name}:{n}: {span}")
    for m in missing:
        print(m)
    print(f"{len(missing)} path(s) not found" if missing else "OK: every path in the references exists")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
