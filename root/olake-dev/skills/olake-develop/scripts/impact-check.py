#!/usr/bin/env python3
"""Check that a config field added or removed in an OLake driver or destination changed in every place that names it.

A config field lives in four places that nothing else compares:
  1. the config struct (its json tag)             drivers/<name>/internal/config.go, destination/<name>/config.go
  2. the JSON schema the UI form is built from    <folder>/resources/spec.json
  3. the UI schema (form sections and grid)       utils/spec/uischema.go
  4. the docs (optional, with --docs)             olake-docs docs/connectors/<name>/, docs/writers/<name>/

A field added to one and forgotten in another passes CI. This compares the change against a base ref and prints
each field that was added in one place but not the others, or removed from one place and left in another.

Usage:
  impact-check.py --olake <olake checkout>                              # working tree against origin/staging
  impact-check.py --olake <olake checkout> --docs <olake-docs checkout> # also the docs pages
  impact-check.py --olake <olake checkout> --only mysql                 # one driver or destination
  impact-check.py --olake <olake checkout> --base v0.6.0 --ref origin/staging   # two refs, no working tree

Exits 1 when a field is missing somewhere, 0 otherwise. A field counts as added or removed when config.go or
spec.json gains or loses it; a field the spec adds is then looked for in every json tag of the driver's or
destination's Go files and of the shared structs in utils/ (SSL, SSH).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TAG_RE = re.compile(r'json:"([^",]+)')
MAP_RE = re.compile(r'"([\w-]+)":\s*(\w+UISchema)\b')


class Tree:
    """Reads files from a checkout's working tree, or from a git ref of it."""

    def __init__(self, root, ref=None):
        self.root, self.ref = Path(root).expanduser(), ref

    def read(self, path):
        if self.ref:
            out = subprocess.run(["git", "-C", str(self.root), "show", f"{self.ref}:{path}"],
                                 capture_output=True, text=True)
            return out.stdout if out.returncode == 0 else None
        file = self.root / path
        return file.read_text() if file.is_file() else None

    def files(self, folder):
        """Paths of the files under folder."""
        if self.ref:
            out = subprocess.run(["git", "-C", str(self.root), "ls-tree", "-r", "--name-only", self.ref, folder],
                                 capture_output=True, text=True)
            return out.stdout.split()
        base = self.root / folder
        return [str(p.relative_to(self.root)) for p in base.rglob("*") if p.is_file()] if base.is_dir() else []

    def folders(self, folder):
        """Names of the folders directly under folder."""
        return {f[len(folder) + 1:].split("/")[0] for f in self.files(folder) if "/" in f[len(folder) + 1:]}


def struct_fields(tree, folder):
    """Every json tag in the Go files of folder and in the shared structs of utils/, tests left out."""
    shared = [f for f in tree.files("utils") if f.count("/") == 1]
    names = set()
    for path in tree.files(folder) + shared:
        if path.endswith(".go") and not path.endswith("_test.go"):
            names.update(tag for tag in TAG_RE.findall(tree.read(path) or "") if tag != "-")
    return names


def spec_fields(source):
    """Every property name in the spec, at any depth."""
    names = set()

    def walk(node):
        if isinstance(node, dict):
            properties = node.get("properties")
            if isinstance(properties, dict):
                names.update(properties)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    try:
        walk(json.loads(source or "{}"))
    except json.JSONDecodeError as err:
        sys.exit(f"error: spec.json does not parse: {err}")
    return names


def ui_schema(uischema, name):
    """Text of the UI schema constant of `name`, or "" when it has none."""
    const = dict(MAP_RE.findall(uischema or "")).get(name)
    match = re.search(rf"\b{const}\s*=\s*`(.*?)`", uischema, re.S) if const else None
    return match.group(1) if match else ""


def docs_text(docs, name):
    for folder in (f"docs/connectors/{name}", f"docs/writers/{name}"):
        pages = [docs.read(f) or "" for f in docs.files(folder) if f.endswith((".md", ".mdx"))]
        if pages:
            return folder, "\n".join(pages)
    return None, ""


def places(tree, kind, name):
    """config.go and spec.json of one driver or destination with the field names each holds, and the code folder."""
    folder = f"drivers/{name}" if kind == "drivers" else f"destination/{name}"
    code = f"{folder}/internal" if kind == "drivers" else folder
    config, spec = f"{code}/config.go", f"{folder}/resources/spec.json"
    tags = {tag for tag in TAG_RE.findall(tree.read(config) or "") if tag != "-"}
    return {config: tags, spec: spec_fields(tree.read(spec))}, code


def check(base, head, docs, kind, name):
    """Problems for one driver or destination, as lines."""
    (before, _), (after, code) = places(base, kind, name), places(head, kind, name)
    if head.read(f"{code.removesuffix('/internal')}/resources/spec.json") is None:
        return [], [], []
    ui = ui_schema(head.read("utils/spec/uischema.go"), name)
    was, now = set().union(*before.values()), set().union(*after.values())
    structs = struct_fields(head, code)
    problems = []
    for field in sorted(now - was):
        missing = [place for place, fields in after.items()
                   if field not in fields and not (place.endswith(".go") and field in structs)]
        if f'"{field}"' not in ui:
            missing.append("utils/spec/uischema.go")
        if docs:
            folder, text = docs_text(docs, name)
            if field not in text:
                missing.append(f"olake-docs {folder or 'docs/ (no page folder for ' + name + ')'}")
        if missing:
            problems.append(f"  added {field}: missing in {', '.join(missing)}")
    for field in sorted(was):
        gone = [place for place in after if field in before[place] and field not in after[place]]
        left = [place for place, fields in after.items() if field in fields]
        if gone and f'"{field}"' in ui:
            left.append("utils/spec/uischema.go")
        if gone and left:
            problems.append(f"  removed {field} from {', '.join(gone)}: still in {', '.join(left)}")
    return sorted(now - was), sorted(was - now), problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--olake", required=True, help="path of the olake (olake-go) checkout")
    parser.add_argument("--docs", help="path of the olake-docs checkout; adds the docs check (its working tree)")
    parser.add_argument("--base", default="origin/staging", help="git ref the change is compared with")
    parser.add_argument("--ref", help="git ref holding the change (default: the working tree)")
    parser.add_argument("--only", help="one driver or destination name, for example mysql or iceberg")
    args = parser.parse_args()

    base, head = Tree(args.olake, args.base), Tree(args.olake, args.ref)
    docs = Tree(args.docs) if args.docs else None
    if head.read("utils/spec/uischema.go") is None:
        sys.exit(f"error: utils/spec/uischema.go not found in {args.olake}; is this the olake checkout?")

    failed = changed = 0
    for kind, folder in (("drivers", "drivers"), ("destinations", "destination")):
        for name in sorted(head.folders(folder) | base.folders(folder)):
            if args.only and name != args.only:
                continue
            added, removed, problems = check(base, head, docs, kind, name)
            if not (added or removed or problems):
                continue
            changed += 1
            print(f"{folder}/{name}: added {', '.join(added) or 'none'}; removed {', '.join(removed) or 'none'}")
            if problems:
                failed += 1
                print("\n".join(problems))
    if not changed:
        print(f"OK: no config field added or removed against {args.base}")
    elif failed:
        sys.exit(1)
    else:
        print("OK: every added or removed field changed in every place")


if __name__ == "__main__":
    main()
