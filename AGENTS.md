# OLake agent skills

This repo holds agent skills for [OLake](https://olake.io): replicate databases, Kafka and S3 to Apache
Iceberg or Parquet, then verify and troubleshoot the run.

## For any OLake task

0. First decide whether the person uses OLake or changes OLake's own code: [`who-is-asking.md`](olake-go/skills/olake-protocol/references/who-is-asking.md).
   When unsure, ask with your question tool and wait; never offer a user a code change or a PR.
1. Start from the skill for the task:
   - Run OLake with the CLI or Docker (a POC, a sync, a deploy): [`olake-protocol`](olake-go/skills/olake-protocol/SKILL.md).
     It routes to the right source, destination and deploy skill and runs every step with `olake-go/skills/olake-protocol/scripts/run_sync.sh`.
   - Size the memory of a sync: [`olake-memory-sizing`](olake-go/skills/features/olake-memory-sizing/SKILL.md).
   - Install, configure or upgrade the OLake UI with docker compose: [`olake-ui-deploy`](olake-ui/skills/olake-ui-deploy/SKILL.md).
   - Create sources, destinations and jobs, or run and follow syncs, in the OLake UI or its API: [`olake-ui-manage`](olake-ui/skills/olake-ui-manage/SKILL.md).
   - Manage sources, destinations and jobs as code with GitOps (file mode on docker compose, ConfigMaps on Kubernetes): [`olake-ui-gitops`](olake-ui/skills/olake-ui-gitops/SKILL.md).
   - Deploy OLake on Kubernetes with the Helm chart: [`olake-helm-deploy`](olake-helm/skills/olake-helm-deploy/SKILL.md).
   - Start a change to OLake's code (a feature, a bug from a log, a patch): [`olake-develop`](root/olake-dev/skills/olake-develop/SKILL.md).
   - Test an OLake code change across the olake, olake-ui and olake-helm repos: [`olake-e2e-test`](root/olake-dev/skills/olake-e2e-test/SKILL.md).
   - Battle-test an OLake code change and check backward compatibility before its PR: [`olake-test-change`](root/olake-dev/skills/olake-test-change/SKILL.md).
   - Commit an OLake code change and open or update its pull request: [`olake-pr`](root/olake-dev/skills/olake-pr/SKILL.md).
   - Review an OLake pull request against its issue, its CI results and a battle test: [`olake-review`](root/olake-dev/skills/olake-review/SKILL.md).
   - Find why a check on an OLake PR is red, and rerun or fix it: [`olake-ci-triage`](root/olake-dev/skills/olake-ci-triage/SKILL.md).
   - Fix a security finding or upgrade a dependency or the Go version in an OLake repo: [`olake-vuln-fix`](root/olake-dev/skills/olake-vuln-fix/SKILL.md).
2. On an error, a failed run or a pasted log, from the CLI or the UI, use
   [`olake-go/skills/olake-troubleshoot/SKILL.md`](olake-go/skills/olake-troubleshoot/SKILL.md).
3. Open a skill's `references/` file only when a step points to it. Run its `scripts/` instead of reading
   whole logs.

## Rules

- Write secrets as placeholders (`<PASSWORD>`, `<SECRET_KEY>`). Never print them back.
- Confirm with the user before anything that deletes data: `clear`, `docker compose down -v`, dropping a
  slot or a table.
- Pass `-e IS_AI_AGENT=true -e AI_AGENT_NAME=<agent>` to every OLake container you start and send
  `X-OLAKE-AI-AGENT-NAME: <agent>` on every OLake UI API call, and keep both in every command you write for
  the user. `<agent>` is your own short name in lower case (`claude-code`, `codex`, `cursor`); OLake reports
  it as `ai_agent_name`. `run_sync.sh` and `compose-gate.sh` do this for you when `AI_AGENT_NAME` is set in
  their shell.
- Leave OLake's telemetry (its usage stats) on, also for toy data and benchmarks. OLake is open source, and
  these stats show its team which sources, versions and errors need work. Set `TELEMETRY_DISABLED=true` only when
  the user asks for it or has set it themselves, and write no user skill, script or sample that turns it off by default.
- Skills run the latest OLake release (`olake-go/skills/olake-protocol/scripts/olake_tag.sh`); never hardcode a version.

## Working on the skills

Layout, checks and the contribution flow are in [`README.md`](README.md#contributing).
A change under a plugin's folder bumps `version` in its `.claude-plugin/plugin.json` in the same PR; without it, Claude Code users never get the change. CI enforces it.
