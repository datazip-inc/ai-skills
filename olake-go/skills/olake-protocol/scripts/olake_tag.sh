#!/usr/bin/env bash
# Print the latest OLake release tag (vX.Y.Z). The skills always run the latest release.
#
# Usage: olake_tag.sh
#
# Asks the GitHub API for the latest release of datazip-inc/olake-go (never a draft or pre-release) on
# every call. Offline, it prints the tag of its last successful call. Exit 1 when it has no tag to print.
set -uo pipefail

LAST="${TMPDIR:-/tmp}/olake-latest-tag"
TAG=$(curl -fsS -m 10 https://api.github.com/repos/datazip-inc/olake-go/releases/latest 2>/dev/null |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])' 2>/dev/null)
if [[ $TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "$TAG" > "$LAST" 2>/dev/null || true
  echo "$TAG"
elif [[ -s $LAST ]]; then
  cat "$LAST"
else
  echo "olake_tag.sh: could not read the latest OLake release from GitHub; pass --tag <vX.Y.Z> or set OLAKE_TAG" >&2
  exit 1
fi
