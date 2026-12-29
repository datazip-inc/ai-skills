#!/usr/bin/env bash
# Run the OLake CLI path for one source and print a short summary per stage.
# Full logs stay in the config folder; only the deciding lines are printed.
#
# Usage: run_sync.sh <source> <CONFIG_DIR> [options]
#   <source>       postgres mysql mongodb mssql oracle db2 s3 kafka
#   <CONFIG_DIR>   folder with source.json and destination.json
# Options:
#   --tag <tag>        image tag (default: $OLAKE_TAG, else the latest release, from olake_tag.sh)
#   --network <name>   docker network, e.g. olake-poc for the local Iceberg stack
#   --stages <list>    comma-separated, default check,discover,sync
#                      (check = check-source,check-destination). clear-destination deletes the destination
#                      data and the state of the selected streams: it runs only when named, after the
#                      user said yes, and passes state.json when there is one.
#   --only <list>      clear-destination only, refused with other stages or an empty list: comma-separated
#                      namespace.stream (public.orders) to clear instead of every selected stream;
#                      selected_streams.json itself is not changed.
#   --state            pass --state state.json to sync (rerun of incremental or cdc streams)
#   --env KEY=VALUE    set a variable in the OLake container (repeatable). TELEMETRY_DISABLED is only for
#                      the user to set; this shell's value is passed on. IS_AI_AGENT=true is always set and cannot change.
#                      AI_AGENT_NAME comes from this shell (your agent: claude-code, codex, cursor), default
#                      ai-skills, and cannot be set with --env.
#   --memory <MB>m     memory limit of the container, from olake-memory-sizing
#   --secrets <file>   KEY=VALUE lines that fill ${KEY} placeholders in source.json and destination.json.
#                      The value is everything after the first =, as is; one pair of outer quotes is
#                      removed. No escapes, no multi-line values. Keep the file outside CONFIG_DIR.
#                      Placeholders are also filled from the environment; the file wins.
#                      The filled copy exists only during the run; the configs keep the placeholders.
#                      An empty value counts as not set.
#
# A config that still holds a <UPPER_CASE> placeholder (a field the user has not filled yet) is refused
# before any container starts, with the fields to fill. After a sync it prints where the tables landed.
#
# Exit code: 0 when every stage passed, 1 on the first failed stage.
set -uo pipefail

usage() { sed -n '2,31p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[[ $# -lt 2 ]] && usage

SOURCE=$1
DIR=$(cd "$2" 2>/dev/null && pwd) || { echo "config folder not found: $2"; exit 2; }
shift 2
TAG=${OLAKE_TAG:-}
NETWORK=""
STAGES="check,discover,sync"
STATE=""
ONLY=""
ONLY_SET=""
SECRETS=""
ENV_ARGS=()
# docker passes no host variable on its own: keep telemetry off when the user turned it off in this shell.
[[ -n ${TELEMETRY_DISABLED:-} ]] && ENV_ARGS+=(-e "TELEMETRY_DISABLED=$TELEMETRY_DISABLED")
while [[ $# -gt 0 ]]; do
  case $1 in
    --tag) TAG=$2; shift 2 ;;
    --network) NETWORK=$2; shift 2 ;;
    --stages) STAGES=$2; shift 2 ;;
    --state) STATE=1; shift ;;
    --only)
      [[ $# -ge 2 ]] || { echo "--only needs namespace.stream[,...]"; exit 2; }
      ONLY=$2; ONLY_SET=1; shift 2 ;;
    --memory) ENV_ARGS+=(--memory "$2"); shift 2 ;;
    --env)
      [[ ${2:-} == [A-Za-z_]*=* && ${2%%=*} != IS_AI_AGENT && ${2%%=*} != AI_AGENT_NAME ]] \
        || { echo "--env needs KEY=VALUE; IS_AI_AGENT cannot change, set AI_AGENT_NAME in the shell"; exit 2; }
      ENV_ARGS+=(-e "$2"); shift 2 ;;
    --secrets)
      SECRETS=$(cd "$(dirname "${2:-}")" 2>/dev/null && pwd)/$(basename "${2:-}")
      [[ -f $SECRETS ]] || { echo "secrets file not found: ${2:-}"; exit 2; }
      # CONFIG_DIR is mounted into the container and is what users zip or commit with the logs.
      [[ $SECRETS != "$DIR"/* ]] || { echo "keep the secrets file outside $DIR, e.g. $DIR.secrets.env"; exit 2; }
      shift 2 ;;
    *) usage ;;
  esac
done
if [[ -n $ONLY_SET ]]; then
  # An empty list must never fall back to clearing every selected stream.
  [[ ${ONLY//[ ,]/} ]] || { echo "--only needs namespace.stream[,...], got an empty list"; exit 2; }
  [[ ,$STAGES, == *,clear-destination,* ]] || { echo "--only works only with --stages clear-destination"; exit 2; }
fi

if [[ -z $TAG ]]; then TAG=$("$(dirname "$0")/olake_tag.sh") || exit 2; fi
IMAGE=olakego/source-$SOURCE:$TAG
# IS_AI_AGENT=true: OLake reports the run as agent-driven (is_ai_agent) in its usage stats, and
# AI_AGENT_NAME as ai_agent_name. Only [A-Za-z0-9._-] is kept; OLake lower-cases it.
AGENT_NAME=$(printf '%s' "${AI_AGENT_NAME:-}" | tr -cd 'A-Za-z0-9._-')
RUN=(docker run --rm -e IS_AI_AGENT=true -e "AI_AGENT_NAME=${AGENT_NAME:-ai-skills}" ${ENV_ARGS[@]+"${ENV_ARGS[@]}"} -v "$DIR:/mnt/config")
[[ -n $NETWORK ]] && RUN+=(--network "$NETWORK")

# A config can hold ${NAME} placeholders for secrets. They are filled into a private copy (mode 600)
# that is mounted over the config for the run and deleted when the script exits. A copy left by a
# killed run (kill -9) is deleted here; two runs on one config folder at once are not supported.
rm -rf "$DIR"/.olake-secrets.*

# A <UPPER_CASE> value is a template field the user has not filled yet: OLake would fail on it later
# with a less clear error, or connect to a host named "<HOST>".
python3 - "$DIR" <<'PY' || exit 2
import json, os, re, sys
TODO = re.compile(r"<[A-Z][A-Z0-9_]*>")
todo = []

def walk(value, path):
    if isinstance(value, str) and TODO.search(value):
        todo.append(f"{path} = {TODO.search(value).group(0)}")
    elif isinstance(value, dict):
        for k, v in value.items():
            walk(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            walk(v, f"{path}[{i}]")

for name in ("source.json", "destination.json"):
    path = os.path.join(sys.argv[1], name)
    if not os.path.isfile(path):
        continue
    try:
        config = json.load(open(path))
    except ValueError as e:
        sys.exit(f"{name} is not valid JSON: {e}")
    before = len(todo)
    walk(config, "")
    todo[before:] = [f"{name}: {t}" for t in todo[before:]]
if todo:
    print("Fill these fields first (secrets go in the --secrets file as ${NAME}, not here):")
    print("\n".join(f"  {t}" for t in todo))
    sys.exit(1)
PY
SECRET_DIR=""
CLEANUP=()
trap 'rm -rf ${SECRET_DIR:+"$SECRET_DIR"} ${CLEANUP[@]+"${CLEANUP[@]}"}' EXIT
trap 'exit 130' INT TERM
fill_secrets() {
  local name=$1
  [[ -f $DIR/$name ]] && grep -q '\${[A-Za-z_][A-Za-z0-9_]*}' "$DIR/$name" || return 0
  [[ -n $SECRET_DIR ]] || SECRET_DIR=$(mktemp -d "$DIR/.olake-secrets.XXXXXX") || exit 2
  (umask 077; python3 - "$DIR/$name" "$SECRET_DIR/$name" "$SECRETS" <<'PY'
import json, os, re, sys
src, dst, secrets = sys.argv[1:4]
values = dict(os.environ)
if secrets:
    for line in open(secrets):
        # The value is kept as is, spaces included: only the line ending is removed.
        key, sep, value = line.rstrip("\r\n").partition("=")
        key = key.strip()
        if sep and key and not key.startswith("#"):
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            values[key] = value
# An empty value is a line the user has not filled yet, not an empty secret.
values = {k: v for k, v in values.items() if v != ""}
PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
missing = set()

def sub(match):
    if match.group(1) in values:
        return values[match.group(1)]
    missing.add(match.group(1))
    return match.group(0)

def fill(value):
    if isinstance(value, str):
        return PLACEHOLDER.sub(sub, value)
    if isinstance(value, dict):
        return {k: fill(v) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v) for v in value]
    return value

config = fill(json.load(open(src)))
if missing:
    sys.exit(f"{os.path.basename(src)}: set {', '.join(sorted(missing))} in the environment or the --secrets file (an empty value is not set)")
with open(dst, "w") as f:
    json.dump(config, f)
PY
  ) || exit 2
  RUN+=(-v "$SECRET_DIR/$name:/mnt/config/$name:ro")
}
fill_secrets source.json
fill_secrets destination.json
RUN+=("$IMAGE")
TRIAGE="$(cd "$(dirname "$0")/../.." && pwd)/olake-troubleshoot/scripts/triage_logs.py"

fail() {
  echo "FAILED at $1. Full log: $2"
  if [[ -f $TRIAGE ]] && command -v python3 >/dev/null; then
    python3 "$TRIAGE" "$2"
  else
    grep -i -E 'fatal|error' "$2" | tail -3 | cut -c1-300
  fi
  exit 1
}

# check prints a connectionStatus message; anything but SUCCEEDED is a failure.
check() {
  local name=$1 log="$DIR/$1.log"; shift
  "${RUN[@]}" check "$@" >"$log" 2>&1
  local status
  status=$(grep -o '"status":"[A-Z]*"' "$log" | tail -1 | cut -d'"' -f4)
  if [[ $status == SUCCEEDED ]]; then echo "ok   $name"; else fail "$name (${status:-no status})" "$log"; fi
}

for stage in ${STAGES//,/ }; do
  case $stage in
    check|check-source|check-destination)
      if [[ $stage != check-destination ]]; then
        [[ -f $DIR/source.json ]] || { echo "missing $DIR/source.json"; exit 2; }
        check check-source --config /mnt/config/source.json
      fi
      if [[ $stage != check-source ]]; then
        [[ -f $DIR/destination.json ]] || { echo "missing $DIR/destination.json"; exit 2; }
        check check-destination --destination /mnt/config/destination.json
      fi
      ;;
    discover)
      log="$DIR/discover.log"
      "${RUN[@]}" discover --config /mnt/config/source.json --destination /mnt/config/destination.json >"$log" 2>&1 \
        && [[ -f $DIR/selected_streams.json ]] || fail discover "$log"
      echo "ok   discover"
      python3 - "$DIR" <<'PY' 2>/dev/null || true
import json, os, sys
streams = json.load(open(os.path.join(sys.argv[1], "selected_streams.json")))["selected_streams"]
# discover leaves normalization out of selected_streams.json; the stream then uses
# default_stream_properties from available_streams.json (true for database sources).
defaults = {}
try:
    for entry in json.load(open(os.path.join(sys.argv[1], "available_streams.json")))["streams"]:
        st = entry.get("stream") or {}
        defaults[(st.get("namespace"), st.get("name"))] = (st.get("default_stream_properties") or {}).get("normalization")
except (OSError, ValueError, KeyError, TypeError):
    pass

def normalization(ns, s):
    if "normalization" in s:
        return json.dumps(s["normalization"])
    default = defaults.get((ns, s.get("stream_name")))
    return f"{json.dumps(default) if default is not None else 'unknown'} (default; key not in file)"

items = [(ns, s) for ns, ss in streams.items() for s in ss]
print(f"     {len(items)} stream(s) selected:")
for ns, s in items[:20]:
    print(f"     {ns}.{s.get('stream_name')}  {s.get('sync_mode', '')}  normalization={normalization(ns, s)}")
if len(items) > 20:
    print(f"     ... {len(items) - 20} more")
PY
      ;;
    sync)
      log="$DIR/sync.log"
      args=(sync --config /mnt/config/source.json --destination /mnt/config/destination.json
        --available-streams /mnt/config/available_streams.json --selected-streams /mnt/config/selected_streams.json)
      [[ -n $STATE ]] && args+=(--state /mnt/config/state.json)
      "${RUN[@]}" "${args[@]}" >"$log" 2>&1 || { echo "exit code $?" >>"$log"; fail sync "$log"; }
      # A fatal log line fails the sync even when the exit code is 0. The engine logs JSON ("level":"fatal") to its file
      # and colored console lines ("<date> <time> FATAL <message>") to stdout; match only the level, never a word in a message.
      awk '{ gsub(/\033\[[0-9;]*m/, "") } /"level":"fatal"/ || /^[0-9-]+ [0-9:]+ FATAL / { found = 1 } END { exit !found }' "$log" \
        && fail sync "$log"
      echo "ok   sync"
      records=$(grep -o 'Total records read: [^|"]*' "$log" | tail -1)
      echo "     ${records:-Total records read: not logged}"
      [[ -f $DIR/stats.json ]] && python3 - "$DIR/stats.json" <<'PY' 2>/dev/null || true
import json, sys
s = json.load(open(sys.argv[1]))
print(f"     stats.json: Synced Records {s.get('Synced Records')}, {s.get('Seconds Elapsed')} s")
PY
      if [[ -f $DIR/state.json ]]; then echo "     state.json written (rerun with --state)"; fi
      python3 - "$DIR" <<'PY' 2>/dev/null || true
import json, os, re, sys
d = sys.argv[1]
dest = json.load(open(os.path.join(d, "destination.json")))
writer = dest.get("writer") or {}
kind = str(dest.get("type", "")).upper()
# Only non-secret fields: the catalog type and where the files go. A URL can hold user:password@, so
# hosts are left out.
if kind == "ICEBERG":
    print(f"     destination: Iceberg, catalog_type {writer.get('catalog_type', '?')}")
elif kind == "PARQUET":
    if writer.get("local_path"):
        where = writer["local_path"]
    elif writer.get("s3_bucket"):
        where = f"s3://{writer['s3_bucket']}{writer.get('s3_path', '')}"
    else:
        where = "the storage in destination.json"
    if where.startswith("/mnt/config"):
        where = os.path.join(d, where[len("/mnt/config"):].lstrip("/")) + " (on this machine)"
    print(f"     destination: Parquet under {where}")
selected = json.load(open(os.path.join(d, "selected_streams.json")))["selected_streams"]
names = {}
for entry in json.load(open(os.path.join(d, "available_streams.json")))["streams"]:
    st = entry.get("stream") or {}
    names[(st.get("namespace"), st.get("name"))] = (st.get("destination_database") or "", st.get("destination_table") or st.get("name"))
tables = []
for ns, streams in selected.items():
    for s in streams:
        db, table = names.get((ns, s.get("stream_name")), ("", s.get("stream_name")))
        # OLake turns "postgres_shop:public" into the namespace postgres_shop_public; names are lower case.
        clean = lambda x: re.sub(r"[^a-z0-9_]", "_", x.lower())
        tables.append(f"{clean(db)}.{clean(table)}" if db else clean(table))
print(f"     tables: {', '.join(tables[:10])}{' ...' if len(tables) > 10 else ''}")
print("     next: verify and hand over (olake-protocol step 7)")
PY
      ;;
    clear-destination)
      for f in destination.json available_streams.json selected_streams.json; do
        [[ -f $DIR/$f ]] || { echo "missing $DIR/$f (run discover first)"; exit 2; }
      done
      log="$DIR/clear-destination.log"
      selected=selected_streams.json
      if [[ -n $ONLY_SET ]]; then
        # A filtered copy, so the user's stream selection stays as it is; removed when the script exits.
        selected=.selected-clear.json
        python3 - "$DIR/selected_streams.json" "$DIR/$selected" "$ONLY" <<'PY' || exit 2
import json, sys
src, dst, only = sys.argv[1], sys.argv[2], {x.strip() for x in sys.argv[3].split(",") if x.strip()}
data = json.load(open(src))
kept = {ns: [s for s in ss if f"{ns}.{s.get('stream_name')}" in only] for ns, ss in data["selected_streams"].items()}
kept = {ns: ss for ns, ss in kept.items() if ss}
found = {f"{ns}.{s.get('stream_name')}" for ns, ss in kept.items() for s in ss}
if only - found:
    sys.exit(f"--only: not in selected_streams.json: {', '.join(sorted(only - found))}")
data["selected_streams"] = kept
json.dump(data, open(dst, "w"))
PY
        CLEANUP+=("$DIR/$selected")
      fi
      args=(clear-destination --destination /mnt/config/destination.json
        --available-streams /mnt/config/available_streams.json --selected-streams /mnt/config/$selected)
      [[ -f $DIR/state.json ]] && args+=(--state /mnt/config/state.json)
      "${RUN[@]}" "${args[@]}" >"$log" 2>&1 || fail clear-destination "$log"
      awk '{ gsub(/\033\[[0-9;]*m/, "") } /"level":"fatal"/ || /^[0-9-]+ [0-9:]+ FATAL / { found = 1 } END { exit !found }' "$log" \
        && fail clear-destination "$log"
      echo "ok   clear-destination"
      python3 - "$DIR/$selected" <<'PY' 2>/dev/null || true
import json, sys
streams = json.load(open(sys.argv[1]))["selected_streams"]
names = [f"{ns}.{s.get('stream_name')}" for ns, ss in streams.items() for s in ss]
print(f"     cleared {len(names)} stream(s): {', '.join(names[:10])}{' ...' if len(names) > 10 else ''}")
print("     next sync starts these streams from scratch; keep --state for the others")
PY
      ;;
    *) echo "unknown stage: $stage"; exit 2 ;;
  esac
done
exit 0
