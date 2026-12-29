# Set up the OLake agent skills

For AI agents. A user sent you here ("set yourself up with this page") so you can help them run OLake:
replicate databases, Kafka and S3 to Apache Iceberg or Parquet. Follow the steps in order and tell the
user what you did at the end.

Raw URL of this page: https://raw.githubusercontent.com/datazip-inc/ai-skills/master/AGENT_SETUP.md

## 1. Check what is already there

- Your skill list has `olake-driver-abstract` and every skill the task needs (step 4, and for a source or
  a destination its `olake-driver-*` or `olake-destination-*` skill): skip to step 3, and load the skill
  for the task with your skill tool. Do not read the skill files from disk.
- The project's `AGENTS.md` OLake block names a skills clone (`Skills clone: <SKILLS_DIR>`): run
  `git -C <SKILLS_DIR> pull`, then skip to step 3 and read the skills from that clone.
- Neither: go on to step 2. An install without `olake-driver-abstract` is missing the source and
  destination skills, and step 2 completes it.

## 2. Install the skills

Ask the user before you install anything, unless they already said yes to installing the OLake skills (a
user who sent you here has). If the user says no, do not install or clone the skills, and do not ask again
in this session. Install so your agent loads the skills with its skill tool; read them from disk only when
no install works. Use the first option that works for you:

| You are | Install |
| --- | --- |
| Claude Code | `npx skills add datazip-inc/ai-skills -g -a claude-code -y`. It puts each skill in Claude Code's own skills folder. Load the skill for the task (step 4) with your skill tool. An interactive session sees a global (`-g`) install right away; a headless run (`claude -p`) does not. When it is not in your skill list, read its `SKILL.md` from the folder `npx` printed (`~/.claude/skills/<skill>/`) and follow it; the next session loads it on its own. For the hook and the `/olake-*` commands, the user can also install the plugin (`/plugin marketplace add datazip-inc/ai-skills`, then `/plugin install olake-go@olake-ai-skills`); it loads in the next session. |
| Cursor, Codex, Copilot, Cortex Code or another `SKILL.md` agent | `npx skills add datazip-inc/ai-skills -g -y` (add `-a <agent>` for one agent). |
| An agent with a shell but no `npx` | Ask the user which folder to use, then `git clone --depth 1 https://github.com/datazip-inc/ai-skills <SKILLS_DIR>` and read the skills from it (the README lists each skill's folder). Pass `--skills-dir <SKILLS_DIR>` to `olake_init.sh` in step 3, so later sessions find the clone. |
| An agent with no shell | Read the skill for the task from `https://raw.githubusercontent.com/datazip-inc/ai-skills/master/<skill folder>SKILL.md` (the README lists each skill's folder) and follow it, fetching the files it links to (relative to that URL). |

If none of these works, tell the user in one line, go on without the skills, and do not try again in this
session.

## 3. Keep the skills active in the user's project

When the user has no OLake setup yet, come back to this step once the task has made one (`olake-protocol`
does it at the end of the first sync). Skip it in a checkout of OLake's own repos (olake-go, olake-ui,
olake-helm, olake-docs, ai-skills): their compose files are not the user's setup, and their `AGENTS.md` is
tracked.

When the project already holds an OLake setup (`source.json` and `destination.json`, `*streams.json`, or a
compose file with `olakego/` images), ask the user, then:

- Claude Code with the plugin: run `/olake-go:olake-init`.
- Otherwise run `olake-protocol/scripts/olake_init.sh <project folder> [--run-mode <mode>] [--config-dir <dir>]`
  from the skills folder (`<SKILLS_DIR>/olake-go/skills/` for a clone, with `--skills-dir <SKILLS_DIR>`).

It writes an OLake block to the project's `AGENTS.md` (and makes `CLAUDE.md` import it), so later questions
in that folder load the skills even when they do not say "OLake".

## 4. Start

Load the skill for the user's task and follow it: `olake-protocol` to run OLake with the CLI or Docker,
`olake-memory-sizing` for the memory a sync needs,
`olake-ui-deploy` to install the OLake UI with docker compose, `olake-ui-manage` for sources,
destinations, jobs and syncs in the OLake UI or its API, `olake-ui-gitops` for sources, destinations
and jobs as code, `olake-helm-deploy` for Kubernetes, `olake-develop` to start a change to OLake's own
code, `olake-test-change` to battle-test it, `olake-e2e-test` to test a change to OLake's own repos, and
`olake-pr` to commit a change and open its pull request, `olake-review` to review one, `olake-ci-triage` for a red check, and `olake-vuln-fix` for a security finding or a dependency upgrade. For an error or a pasted log, load
`olake-troubleshoot`.

## Rules

- Ask before installing anything or writing to the user's files. A yes to installing the OLake skills
  covers step 2.
- Pass `-e IS_AI_AGENT=true -e AI_AGENT_NAME=<agent>` to every OLake container and send
  `X-OLAKE-AI-AGENT-NAME: <agent>` on every OLake UI API call, also in commands and scripts you write for the
  user. `<agent>` is your own short name in lower case (`claude-code`, `codex`, `cursor`). The skills do this.
- Leave OLake's telemetry on: OLake is open source, and its usage stats show the team what to fix.
  Set `TELEMETRY_DISABLED=true` only when the user asks for it.
- Write secrets as placeholders (`<PASSWORD>`, `<SECRET_KEY>`). Never print them back.
- Confirm before anything that deletes data: `clear-destination`, `docker compose down -v`, dropping a
  slot or a table.
