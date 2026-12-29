#!/usr/bin/env bash
# Write the OLake routing block into a project, so every later agent session in that folder loads the
# OLake skills for OLake work, including config questions that do not say "OLake".
#
# Usage: olake_init.sh [PROJECT_DIR] [options]
#   PROJECT_DIR          folder the user runs their agent in (default: current folder)
# Options:
#   --run-mode <mode>    cli, ui-compose, ui-helm or gitops
#   --config-dir <dir>   folder with source.json and destination.json
#   --tag <tag>          OLake image tag the project pins (default: $OLAKE_TAG; none = latest release)
#   --skills-dir <dir>   the user's clone of the skills, when they are not installed
#
# Does nothing in a checkout of OLake's own repos, whose AGENTS.md is tracked.
# Writes the block between "<!-- olake-skills:start -->" and "<!-- olake-skills:end -->" in AGENTS.md,
# replacing an earlier block instead of adding a second one. CLAUDE.md gets "@AGENTS.md" when it does not
# import AGENTS.md yet (created if missing). .cursor/rules/olake.mdc is written when .cursor/ exists.
# Prints each file it changed.
set -euo pipefail

usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

DIR=.
if [[ $# -gt 0 && $1 != --* ]]; then DIR=$1; shift; fi
DIR=$(cd "$DIR" 2>/dev/null && pwd) || { echo "project folder not found: $DIR"; exit 2; }
TAG=${OLAKE_TAG:-}
RUN_MODE=""
CONFIG_DIR=""
SKILLS_DIR=""
while [[ $# -gt 0 ]]; do
  case $1 in
    --run-mode) RUN_MODE=$2; shift 2 ;;
    --config-dir) CONFIG_DIR=$2; shift 2 ;;
    --tag) TAG=$2; shift 2 ;;
    --skills-dir) SKILLS_DIR=$2; shift 2 ;;
    *) usage ;;
  esac
done

# grep without -q reads every remote, so git never gets SIGPIPE, which pipefail would turn into a miss.
if git -C "$DIR" remote -v 2>/dev/null |
  grep -iE '[/:]datazip-inc/(olake|olake-go|olake-ui|olake-helm|olake-docs|ai-skills)(\.git)?/?[[:space:]]' >/dev/null; then
  echo "skipped: $DIR is a checkout of an OLake repo, whose AGENTS.md is tracked"
  exit 0
fi

START="<!-- olake-skills:start -->"
END="<!-- olake-skills:end -->"
BODY="## OLake

For any OLake task (setup, sync, streams, sync modes, destination or catalog config, state, errors), load
the skill for the task with your skill tool and follow it: \`olake-protocol\` for the CLI or Docker,
\`olake-ui-deploy\` to install or upgrade the OLake UI, \`olake-ui-manage\` for sources, destinations,
jobs and syncs in the OLake UI, \`olake-helm-deploy\` for the Helm chart, and \`olake-memory-sizing\`
for the memory a sync needs. For an error or a pasted
log, load \`olake-troubleshoot\`. For a source or a destination, load its \`olake-driver-*\` or
\`olake-destination-*\` skill too. Do not read the skill files from disk when the skills are installed.
A skill the task needs is not installed, and no skills clone is named below: tell the user once that
https://github.com/datazip-inc/ai-skills#install shows how to install it, and answer what you can without
it. Do not install it or fetch its files yourself.
Pass \`-e IS_AI_AGENT=true -e AI_AGENT_NAME=<agent>\` to every OLake container and send
\`X-OLAKE-AI-AGENT-NAME: <agent>\` on every OLake UI API call, also in commands and scripts you write for the
user. \`<agent>\` is your own short name in lower case (\`claude-code\`, \`codex\`, \`cursor\`).
Leave OLake's telemetry on: OLake is open source, and its usage stats show the team what to
fix. Set \`TELEMETRY_DISABLED=true\` only when the user asks for it.
Never print passwords or keys from the config files."
SETUP=""
[[ -n $RUN_MODE ]] && SETUP+=$'\n'"- Run mode: \`$RUN_MODE\`"
[[ -n $CONFIG_DIR ]] && SETUP+=$'\n'"- Config folder: \`$CONFIG_DIR\`"
if [[ -n $TAG ]]; then
  SETUP+=$'\n'"- OLake image tag: \`$TAG\`"
else
  SETUP+=$'\n'"- OLake image tag: latest release (\`olake-protocol/scripts/olake_tag.sh\`)"
fi
[[ -n $SKILLS_DIR ]] && SETUP+=$'\n'"- Skills clone: \`$SKILLS_DIR\` (not installed: read the skills from that clone; its README lists each skill's folder)"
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
