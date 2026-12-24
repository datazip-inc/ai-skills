#!/bin/bash
# Library for a battle script: source it from battle.sh, define case_<ID> functions, then call battle_run.
# bash 3.2 safe (macOS). The battle script lives in the work folder, never in a repo.
#
#   . battle-lib.sh
#   battle_init <work order id>
#   case_C01() { run_cmd sync-1 <command...>; check C01 olake "row count" 1000 "$(spark_count db.table)"; }
#   battle_run
#
# Knobs (environment, all optional):
#   BRANCH_REF   ref under test, default WORKTREE: the files of REPO_DIR as they are now, uncommitted edits included
#   STAGING_REF  default origin/staging
#   OLD_REF      latest release, for upgrade cases
#   BUILD_REF    the ref this run tests (BRANCH_REF, STAGING_REF or a fault label); "staging" failures never fail the run
#   CASES        space-separated case ids to run, default every case_<ID> function
#   RUN_ID       default a timestamp
#   SKIP_INFRA   1: stacks are already up
#   CLEANUP      1: run battle_cleanup (define it in battle.sh) at the end
#   REPO_DIR     the repo checkout builds read from (its files, index and branches stay as they are)
#
# Exits 1 only when an asserted check fails on a build that is not staging.

set -u
export IS_AI_AGENT=true AI_AGENT_NAME="${AI_AGENT_NAME:-agent}"   # telemetry stays on: only the user turns it off

battle_init() {
  BATTLE_DIR=$(cd "$(dirname "$0")" && pwd)
  WORK_ID=${1:-battle}
  RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}
  STAGING_REF=${STAGING_REF:-origin/staging}
  BRANCH_REF=${BRANCH_REF:-WORKTREE}
  BUILD_REF=${BUILD_REF:-$BRANCH_REF}
  WORKTREE_ID=
  if [ -n "${REPO_DIR:-}" ]; then WORKTREE_ID=$(change_id) || return 1; fi
  BUILD_ID=$(build_id)
  RUN_DIR="$BATTLE_DIR/runs/$RUN_ID"
  mkdir -p "$RUN_DIR/logs" "$BATTLE_DIR/builds"
  RESULTS="$RUN_DIR/results.tsv"
  printf 'build\tbuild_id\tcase\tscope\tcheck\texpected\tgot\tverdict\n' > "$RESULTS"
  echo "battle $WORK_ID run $RUN_ID, build $BUILD_REF ($BUILD_ID), results in $RUN_DIR"
}

# run_cmd <log name> <command...>: runs the command, its output in logs/<name>.log; returns its exit status.
run_cmd() {
  local name=$1; shift
  echo "+ $*" > "$RUN_DIR/logs/$name.log"
  "$@" >> "$RUN_DIR/logs/$name.log" 2>&1
  local rc=$?
  echo "exit $rc" >> "$RUN_DIR/logs/$name.log"
  return $rc
}

# check <case> <scope> <check name> <expected> <got> [asserted|shown]: records one row; exact string match.
check() {
  local case=$1 scope=$2 name=$3 expected=$4 got=$5 mode=${6:-asserted} verdict
  if [ "$expected" = "$got" ]; then verdict=PASS; elif [ "$mode" = shown ]; then verdict=SHOWN; else verdict=FAIL; fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$BUILD_REF" "$BUILD_ID" "$case" "$scope" "$name" "$expected" "$got" "$verdict" \
    | tr -d '\r' >> "$RESULTS"
  [ "$verdict" = FAIL ] && echo "FAIL $case $name: expected [$expected] got [$got]"
  return 0
}

# change_id: the git tree id of REPO_DIR's files as they are now: tracked and new files, their names and contents,
# uncommitted edits included, ignored files not. It stages them in a temporary index, so the checkout's own index
# stays as it is; cp -p keeps the index time git needs to notice a same-second edit.
change_id() {
  local index rc=0
  index=$(mktemp) || return 1
  { cp -p "$(git -C "$REPO_DIR" rev-parse --absolute-git-dir)/index" "$index" \
      && GIT_INDEX_FILE=$index git -C "$REPO_DIR" add -A && GIT_INDEX_FILE=$index git -C "$REPO_DIR" write-tree; } || rc=1
  rm -f "$index" "$index.lock"
  return $rc
}

# build_id: names the code of this run in the results, as in its image tag: the commit of BUILD_REF, or the change id
# for WORKTREE and for a fault label, which is no ref. "-" without REPO_DIR (images built elsewhere).
build_id() {
  if [ -z "${REPO_DIR:-}" ]; then echo -; return 0; fi
  if [ "$BUILD_REF" != WORKTREE ] && git -C "$REPO_DIR" rev-parse --verify --quiet --short=12 "$BUILD_REF^{commit}"; then return 0; fi
  printf 'wt-%.12s\n' "$WORKTREE_ID"
}

# battle_build olake <ref> <driver>: builds olakego/source-<driver>:battle-<id> from git archive, once per id, and
# prints the image name. <ref> WORKTREE is the change id battle_init took, so every edit gets a new
# build and an edit made during a run waits for the next one.
# Other repos: build with olake-e2e-test and pass the image in.
battle_build() {
  local repo=$1 ref=$2 driver=${3:-} id dir image
  : "${REPO_DIR:?set REPO_DIR to the olake checkout}"
  if [ "$ref" = WORKTREE ]; then
    ref=${WORKTREE_ID:-$(change_id)} || return 1
    id="wt-$(printf %.12s "$ref")"
  else
    id=$(git -C "$REPO_DIR" rev-parse --short=12 "$ref") || return 1
  fi
  image="olakego/source-$driver:battle-$id"
  if docker image inspect "$image" > /dev/null 2>&1; then echo "$image"; return 0; fi
  dir="$BATTLE_DIR/builds/$repo-$id"
  if [ ! -d "$dir" ]; then
    mkdir -p "$dir" && git -C "$REPO_DIR" archive "$ref" | tar -x -C "$dir" || return 1
  fi
  run_cmd "build-$driver-$id" make -C "$dir" "docker.$driver.build" "IMAGE_TAG=battle-$id" || return 1
  docker image inspect "$image" > /dev/null 2>&1 || { echo "build did not produce $image" >&2; return 1; }
  echo "$image"
}

# spark_sql <query>: prints the rows; fails the read loudly, since a failed read looks like an empty table.
spark_sql() {
  local out
  out=$(docker exec spark-iceberg spark-sql -S -e "$1" 2> "$RUN_DIR/logs/spark-last.err") || {
    echo "SPARK_ERROR"; return 1; }
  printf '%s\n' "$out" | sed '/^$/d'
}

# spark_count <db.table> [where]: live row count from the olake_iceberg catalog.
spark_count() {
  spark_sql "SELECT count(*) FROM olake_iceberg.$1 WHERE ${2:-_op_type <> 'd'}" | tail -1
}

# battle_run: runs every case in CASES (default all case_* functions), writes summary.txt, sets the exit status.
battle_run() {
  local cases=${CASES:-$(declare -F | awk '{print $3}' | sed -n 's/^case_//p')} c
  for c in $cases; do
    echo "== $c"
    "case_$c" || check "$c" - "case ran" 0 "$?"
  done
  [ "${CLEANUP:-0}" = 1 ] && declare -F battle_cleanup > /dev/null && battle_cleanup
  local pass fail shown
  pass=$(awk -F'\t' 'NR>1 && $8=="PASS"' "$RESULTS" | wc -l | tr -d ' ')
  fail=$(awk -F'\t' 'NR>1 && $8=="FAIL"' "$RESULTS" | wc -l | tr -d ' ')
  shown=$(awk -F'\t' 'NR>1 && $8=="SHOWN"' "$RESULTS" | wc -l | tr -d ' ')
  {
    echo "run $RUN_ID build $BUILD_REF ($BUILD_ID): $pass passed, $fail failed, $shown shown"
    awk -F'\t' 'NR>1 && $8=="FAIL" {print "FAIL " $3 " " $5 ": expected [" $6 "] got [" $7 "]"}' "$RESULTS"
  } | tee "$RUN_DIR/summary.txt"
  if [ "$fail" -gt 0 ] && [ "$BUILD_REF" != "$STAGING_REF" ]; then exit 1; fi
  exit 0
}
