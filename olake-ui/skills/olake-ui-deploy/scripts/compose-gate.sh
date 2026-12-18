#!/bin/bash
# Deploy gate for the OLake compose stack: wait until every service is ready, log in, and show the images in use.
# Reads the services from the running project itself, so it needs no list of service names.
#
# Used by the olake-ui-deploy and olake-e2e-test skills: keep the two copies identical.
#
# Usage: compose-gate.sh <project> <run-dir> [timeout-seconds] [ui-url]
#   project          the stack's compose project: the stack folder's name, or the name given with -p
#   run-dir          gets <run-dir>/olake.curl, the options of every later API call (the agent header, JSON content type
#                    and the session cookie), and the login fills its cookie jar, <run-dir>/cookies.txt
#   timeout-seconds  default 180: a start with the images already pulled takes about a minute
#   ui-url           default http://localhost:8000; pass it when the UI is published on another host port
# Environment: OLAKE_USERNAME and OLAKE_PASSWORD, the admin login, when it is not the default admin / password.
#
# Ready means: a service with a healthcheck is healthy, a one-shot service (migration, signup-init) exited 0
# (signup-init may exit 1 with HTTP 409 on a later start, when the admin user already exists),
# and every other service is running. Then POST /login with the admin login must return 200.
# It stops at the first broken state instead of waiting out the timeout: a one-shot that stays failed or a service
# that stays unhealthy across two polls, or a long-running service (restart always or unless-stopped) restarted twice
# during the gate, or a long-running service that is stopped (exited, whatever its exit code).
# Long-running services start behind service_healthy conditions, so a normal start never restarts one.
# Prints one line per poll while waiting, then one line per service, the login result and the images,
# and ends with "GATE PASS" (exit 0) or "GATE FAIL: <reason>" (exit 1). Exit 2 on bad input.
set -u

project=${1:-}
run_dir=${2:-}
timeout=${3:-180}
url=${4:-http://localhost:8000}
[ -n "$project" ] && [ -d "$run_dir" ] || { echo "usage: compose-gate.sh <project> <run-dir> [timeout-seconds] [ui-url]" >&2; exit 2; }
run_dir=$(cd "$run_dir" && pwd) # curl resolves the paths in a config file against the working directory, so they must be absolute

poll=10 # seconds between checks: compose health checks run every 10 to 30 seconds, so faster polling adds nothing
deadline=$(( $(date +%s) + timeout ))
failed_before=""

# "|" separates the fields: with a tab, read would merge the empty Health field of a service without a healthcheck.
services() { docker compose -p "$project" ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}' 2> /dev/null; }
# "<service>|<restart count>" for each long-running service; one-shots retry by design (on-failure) and are left out.
restarts() {
  docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}|{{.RestartCount}}|{{.HostConfig.RestartPolicy.Name}}' \
    $(docker compose -p "$project" ps -aq 2> /dev/null) 2> /dev/null | awk -F'|' '$3 == "always" || $3 == "unless-stopped" { print $1 "|" $2 }'
}
restarts_at_start=$(restarts)
# True for a long-running service. Read on each call: a container created late is not in restarts_at_start.
long_running() { restarts | grep -q "^$1|"; }

while :; do
  rows=$(services)
  [ -n "$rows" ] || { echo "GATE FAIL: compose project '$project' has no containers"; exit 1; }
  waiting=""
  failed=""
  while IFS='|' read -r svc state health code; do
    case "$state/$health" in
      running/healthy | running/) ;;                      # ready; no healthcheck means running is enough
      exited/*)
        # signup-init runs again on every "up" and gets HTTP 409 once the admin user exists: that is done, not failed.
        if long_running "$svc"; then
          failed="$failed $svc(stopped, exit=$code)" # only a one-shot may end; Docker restarts these unless someone stopped them
        elif [ "$code" != 0 ] && ! { [ "$svc" = signup-init ] && docker compose -p "$project" logs signup-init 2> /dev/null | grep -q 'HTTP 409'; }; then
          failed="$failed $svc(exit=$code)"
        fi ;;
      running/unhealthy) failed="$failed $svc(unhealthy)" ;;
      *) waiting="$waiting $svc($state${health:+/$health})" ;; # created, restarting, running/starting
    esac
  done <<< "$rows"
  # A crash loop: the restart count only grows, so one poll is enough evidence.
  crashed=$(restarts | while IFS='|' read -r svc n; do
    before=$(printf '%s\n' "$restarts_at_start" | awk -F'|' -v s="$svc" '$1 == s { print $2 }')
    [ $(( n - ${before:-0} )) -ge 2 ] && printf ' %s(restarted %s times)' "$svc" $(( n - ${before:-0} ))
  done)
  if [ -n "$crashed" ]; then
    printf '%s\n' "$rows" | awk -F'|' '{ printf "%s %s %s exit=%s\n", $1, $2, ($3 == "" ? "-" : $3), $4 }'
    echo "GATE FAIL: crash loop:$crashed"
    exit 1
  fi
  # A one-shot with "restart: on-failure" shows a non-zero exit between retries, and a health check can fail once
  # while a service starts: fail only when the same state stays across two polls.
  if [ -n "$failed" ] && [ "$failed" = "$failed_before" ]; then
    printf '%s\n' "$rows" | awk -F'|' '{ printf "%s %s %s exit=%s\n", $1, $2, ($3 == "" ? "-" : $3), $4 }'
    echo "GATE FAIL: failed:$failed"
    exit 1
  fi
  failed_before=$failed
  [ -z "$waiting$failed" ] && break
  if [ "$(date +%s)" -ge "$deadline" ]; then
    printf '%s\n' "$rows" | awk -F'|' '{ printf "%s %s %s exit=%s\n", $1, $2, ($3 == "" ? "-" : $3), $4 }'
    echo "GATE FAIL: not ready after ${timeout}s:$waiting$failed"
    exit 1
  fi
  echo "waiting:$waiting$failed"
  sleep "$poll"
done

printf '%s\n' "$rows" | awk -F'|' '{ printf "%s %s %s exit=%s\n", $1, $2, ($3 == "" ? "-" : $3), $4 }'

# Healthy does not always mean serving: the login is the real readiness check, and its cookie is reused later.
json_string() { local s=${1//\\/\\\\}; printf '"%s"' "${s//\"/\\\"}"; }
login_body="{\"username\":$(json_string "${OLAKE_USERNAME:-admin}"),\"password\":$(json_string "${OLAKE_PASSWORD:-password}")}"
# X-OLAKE-AI-AGENT-NAME marks the calls as made by an AI agent in OLake's usage stats (olake-ui AGENTS.md); its
# value, AI_AGENT_NAME from this shell (claude-code, codex, cursor; default ai-skills), is sent as ai_agent_name.
agent_name=$(printf '%s' "${AI_AGENT_NAME:-}" | tr -cd 'A-Za-z0-9._-')
agent_name=${agent_name:-ai-skills}
printf '%s\n' "header = \"X-OLAKE-AI-AGENT-NAME: $agent_name\"" 'header = "Content-Type: application/json"' \
  "cookie = \"$run_dir/cookies.txt\"" "cookie-jar = \"$run_dir/cookies.txt\"" > "$run_dir/olake.curl"
code=000
while :; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -H "X-OLAKE-AI-AGENT-NAME: $agent_name" -H 'Content-Type: application/json' \
    -b "$run_dir/cookies.txt" -c "$run_dir/cookies.txt" -d "$login_body" "$url/login" || true)
  [ "$code" = 200 ] && break
  [ "$(date +%s)" -ge "$deadline" ] && { echo "GATE FAIL: POST $url/login returned $code"; exit 1; }
  sleep "$poll"
done
echo "login=200 curl-config=$run_dir/olake.curl"

for c in olake-ui olake-temporal-worker; do
  img=$(docker inspect --format '{{.Config.Image}}' "$c" 2> /dev/null) || img=missing
  echo "image $c=$img"
done
echo "GATE PASS"
