#!/usr/bin/env bash
# Ask the user for the secrets the OLake configs need, with hidden input, and save them for run_sync.sh.
# The user runs it in their own terminal: an agent's shell has no keyboard, so the agent only runs --list.
#
# Usage: secrets.sh <CONFIG_DIR> [--list]
#   <CONFIG_DIR>   folder with source.json and destination.json
#   --list         print each secret the configs need and whether it is set; no values, no questions
#
# The secrets are the ${NAME} placeholders in source.json and destination.json. They are saved to
# <CONFIG_DIR>.secrets.env (mode 600), next to the config folder, as NAME=value lines: pass that file to
# run_sync.sh --secrets. Every name is asked; Enter keeps the saved value, or leaves an unset one empty.
# Other lines in the file stay. No value is printed, logged or put on a command line.
#
# Exit code: 0 when every secret is set, 1 when one is still empty, 2 on a usage error.
set -euo pipefail

usage() { sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[[ $# -lt 1 ]] && usage
DIR=$(cd "$1" 2>/dev/null && pwd) || { echo "config folder not found: $1"; exit 2; }
LIST=""
case ${2:-} in
  --list) LIST=1 ;;
  "") ;;
  *) usage ;;
esac
FILE="$DIR.secrets.env"

# One program for both jobs, so the file is read the same way run_sync.sh reads it:
#   names <dir> <file>   prints NAME<TAB>where<TAB>set|empty, one line per placeholder
#   write <file>         reads NAME=value lines on stdin and merges them into the file
PROGRAM=$(cat <<'PY'
import json, os, re, sys

PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

def read_values(path):
    values = {}
    if os.path.isfile(path):
        for line in open(path):
            key, sep, value = line.rstrip("\r\n").partition("=")
            key = key.strip()
            if sep and key and not key.startswith("#"):
                if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                values[key] = value
    return values

def names(folder, path):
    found = {}
    def walk(value, config, path):
        if isinstance(value, str):
            for name in PLACEHOLDER.findall(value):
                found.setdefault(name, f"{config}: {path}")
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, config, f"{path}.{k}" if path else k)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, config, f"{path}[{i}]")
    for config in ("source.json", "destination.json"):
        p = os.path.join(folder, config)
        if os.path.isfile(p):
            try:
                walk(json.load(open(p)), config, "")
            except ValueError as e:
                sys.exit(f"{config} is not valid JSON: {e}")
    values = read_values(path)
    for name, where in found.items():
        print(f"{name}\t{where}\t{'set' if values.get(name) else 'empty'}")

def write(path):
    new = {}
    for line in sys.stdin:
        key, _, value = line.rstrip("\n").partition("=")
        new[key] = value
    lines = open(path).read().splitlines() if os.path.isfile(path) else []
    done = set()
    for i, line in enumerate(lines):
        key = line.partition("=")[0].strip()
        if key in new and new[key] != "" and not key.startswith("#"):
            value = new[key]
            # run_sync.sh removes one pair of matching outer quotes: add one when the value has them.
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = f"'{value}'"
            lines[i] = f"{key}={value}"
        if key in new:
            done.add(key)
    for key, value in new.items():
        if key not in done:
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = f"'{value}'"
            lines.append(f"{key}={value}")
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path + ".tmp", 0o600)
    os.replace(path + ".tmp", path)

if sys.argv[1] == "names":
    names(sys.argv[2], sys.argv[3])
else:
    write(sys.argv[2])
PY
)

ROWS=$(python3 -c "$PROGRAM" names "$DIR" "$FILE") || exit 2
if [[ -z $ROWS ]]; then
  echo "No \${NAME} placeholders in $DIR/source.json or destination.json: no secrets to fill."
  exit 0
fi

report() {
  local rows
  rows=$(python3 -c "$PROGRAM" names "$DIR" "$FILE") || exit 2
  local set empty
  set=$(awk -F'\t' '$3 == "set" { printf "%s%s", sep, $1; sep = ", " }' <<<"$rows")
  empty=$(awk -F'\t' '$3 == "empty" { printf "%s%s", sep, $1; sep = ", " }' <<<"$rows")
  echo "secrets file: $FILE"
  [[ -n $set ]] && echo "set:         $set"
  if [[ -n $empty ]]; then echo "still empty: $empty"; return 1; fi
  return 0
}

if [[ -n $LIST ]]; then
  report
  exit $?
fi

if [[ ! -t 0 ]]; then
  echo "Run this in your own terminal: it asks for each secret with hidden input."
  echo "To see what is set without questions: $0 $DIR --list"
  exit 2
fi

echo "Secrets for $DIR (typing is hidden; Enter keeps the saved value or skips):"
ANSWERS=""
while IFS=$'\t' read -r name where state; do
  hint="Enter skips"
  [[ $state == set ]] && hint="set, Enter keeps it"
  IFS= read -r -s -p "  $name ($where) [$hint]: " value </dev/tty
  echo
  ANSWERS+="$name=$value"$'\n'
done <<<"$ROWS"

# The values reach python on stdin, never as arguments or environment variables.
printf '%s' "$ANSWERS" | python3 -c "$PROGRAM" write "$FILE"
unset ANSWERS value
report
