#!/usr/bin/env bash
# Write the OLake routing block into a project, so every later agent session in that folder loads the
# OLake skills for OLake work, including config questions that do not say "OLake".
#
# Usage: olake_init.sh [PROJECT_DIR] [options]
#   PROJECT_DIR          folder the user runs their agent in (default: current folder)
# Options:
#   --run-mode <mode>    cli, ui-compose, ui-helm or gitops
#   --config-dir <dir>   folder with source.json and destination.json
#   --tag <tag>          OLake image tag (default: $OLAKE_TAG, else olake-go/OLAKE_VERSION)
#
# Writes the block between "<!-- olake-skills:start -->" and "<!-- olake-skills:end -->" in AGENTS.md,
# replacing an earlier block instead of adding a second one. CLAUDE.md gets "@AGENTS.md" when it does not
# import AGENTS.md yet (created if missing). .cursor/rules/olake.mdc is written when .cursor/ exists.
# Prints each file it changed.
set -euo pipefail

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

DIR=.
if [[ $# -gt 0 && $1 != --* ]]; then DIR=$1; shift; fi
DIR=$(cd "$DIR" 2>/dev/null && pwd) || { echo "project folder not found: $DIR"; exit 2; }
VERSION_FILE="$(dirname "$0")/../../../OLAKE_VERSION"
# A git clone of ai-skills (not a plugin or skills-CLI install): record where it is.
SKILLS_DIR=$(cd "$(dirname "$0")/../../../.." && pwd)
git -C "$SKILLS_DIR" remote get-url origin 2>/dev/null | grep -q 'datazip-inc/ai-skills' || SKILLS_DIR=""
TAG=${OLAKE_TAG:-$(cat "$VERSION_FILE" 2>/dev/null || true)}
RUN_MODE=""
CONFIG_DIR=""
while [[ $# -gt 0 ]]; do
  case $1 in
    --run-mode) RUN_MODE=$2; shift 2 ;;
    --config-dir) CONFIG_DIR=$2; shift 2 ;;
    --tag) TAG=$2; shift 2 ;;
    *) usage ;;
  esac
done

START="<!-- olake-skills:start -->"
END="<!-- olake-skills:end -->"
BODY="## OLake

For any OLake task (setup, sync, streams, sync modes, destination or catalog config, state, errors), load
the \`olake-protocol\` skill first and follow it. For an error or a pasted log, load \`olake-troubleshoot\`.
Skills: https://github.com/datazip-inc/ai-skills (install: \`npx skills add datazip-inc/ai-skills\`, or in
Claude Code \`/plugin marketplace add datazip-inc/ai-skills\` then \`/plugin install olake-go@olake-ai-skills\`).
Never print passwords or keys from the config files."
[[ -n $SKILLS_DIR ]] && BODY+=$'\n'"Skills clone: \`$SKILLS_DIR\`. Not installed: run \`git -C $SKILLS_DIR pull\` and read the skills
from the \`skills/\` folder of each plugin in it."
SETUP=""
[[ -n $RUN_MODE ]] && SETUP+=$'\n'"- Run mode: \`$RUN_MODE\`"
[[ -n $CONFIG_DIR ]] && SETUP+=$'\n'"- Config folder: \`$CONFIG_DIR\`"
[[ -n $TAG ]] && SETUP+=$'\n'"- OLake image tag: \`$TAG\`"
[[ -n $SETUP ]] && BODY+=$'\n\n'"This project's OLake setup:$SETUP"
BLOCK="$START"$'\n'"$BODY"$'\n'"$END"

# Replace the block between the markers, or append it.
write_block() {
  local file=$1 tmp
  tmp=$(mktemp)
  if [[ -f $file ]] && grep -qF "$START" "$file"; then
    START="$START" END="$END" BLOCK="$BLOCK" awk '
      $0 == ENVIRON["START"] { print ENVIRON["BLOCK"]; skip = 1; next }
      $0 == ENVIRON["END"]   { skip = 0; next }
      !skip                  { print }
    ' "$file" > "$tmp"
  else
    { [[ -s $file ]] && { cat "$file"; echo; }; echo "$BLOCK"; } > "$tmp"
  fi
  if [[ -f $file ]] && cmp -s "$tmp" "$file"; then rm -f "$tmp"; return; fi
  cat "$tmp" > "$file" && rm -f "$tmp"
  echo "wrote ${file#"$DIR"/}"
}

write_block "$DIR/AGENTS.md"

if [[ ! -f $DIR/CLAUDE.md ]]; then
  echo "@AGENTS.md" > "$DIR/CLAUDE.md"
  echo "wrote CLAUDE.md"
elif ! grep -qx "@AGENTS.md" "$DIR/CLAUDE.md"; then
  write_block "$DIR/CLAUDE.md"
fi

if [[ -d $DIR/.cursor ]]; then
  mkdir -p "$DIR/.cursor/rules"
  RULE="$DIR/.cursor/rules/olake.mdc"
  TMP=$(mktemp)
  printf -- '---\ndescription: OLake setup, sync, config and errors\nalwaysApply: true\n---\n\n%s\n' "$BODY" > "$TMP"
  if [[ -f $RULE ]] && cmp -s "$TMP" "$RULE"; then rm -f "$TMP"; else cat "$TMP" > "$RULE"; rm -f "$TMP"; echo "wrote .cursor/rules/olake.mdc"; fi
fi
