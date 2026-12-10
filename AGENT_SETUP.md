# Set up the OLake agent skills

For AI agents. A user sent you here ("set yourself up with this page") so you can help them run OLake:
replicate databases, Kafka and S3 to Apache Iceberg or Parquet. Follow the steps in order and tell the
user what you did at the end.

Raw URL of this page: https://raw.githubusercontent.com/datazip-inc/ai-skills/master/AGENT_SETUP.md

## 1. Check what is already there

- The skill for the task (step 4) is in your skill list: skip to step 3.
- The project's `AGENTS.md` has an OLake block that names a skills clone: run `git -C <SKILLS_DIR> pull`,
  then skip to step 3 and read the skills from the `skills/` folder of each plugin in `<SKILLS_DIR>`.
- Otherwise ask the user whether they already have a clone of `datazip-inc/ai-skills`, and where. If they
  do, use it as `<SKILLS_DIR>` the same way. Do not guess a path.

## 2. Install the skills

Ask the user before you install anything. Use the first option that works for you:

| You are | Install |
| --- | --- |
| Claude Code | `claude plugin marketplace add datazip-inc/ai-skills`, then `claude plugin install <plugin>@olake-ai-skills` for the plugin of the task (step 4); in the prompt: `/plugin marketplace add ...` and `/plugin install ...`. The skills load in the next session: tell the user to start one. |
| Cursor, Codex, Copilot, Cortex Code or another `SKILL.md` agent | `npx skills add datazip-inc/ai-skills`; add `-g` to load them in every project. |
| An agent with a shell but no installer | Ask the user which folder to clone into (`<SKILLS_DIR>`), then `git clone --depth 1 https://github.com/datazip-inc/ai-skills <SKILLS_DIR>` and read the skills from the `skills/` folder of each plugin in `<SKILLS_DIR>`. |
| An agent with no shell | Read `https://raw.githubusercontent.com/datazip-inc/ai-skills/master/<skill folder from step 4>SKILL.md` and follow it, fetching the files it links to (relative to that URL). |

## 3. Keep the skills active in the user's project

Skip this when the user has no OLake setup yet; `olake-protocol` runs it at the end of the first sync.

When the project already holds an OLake setup (`source.json` and `destination.json`, `*streams.json`, or a
compose file with `olakego/` images), ask the user, then:

- Claude Code with the plugin: run `/olake-init`.
- Otherwise run
  `olake-protocol/scripts/olake_init.sh <project folder> [--run-mode <mode>] [--config-dir <dir>]`
  from the skills folder (`<SKILLS_DIR>/olake-go/skills/` for a clone). For a clone it records
  `<SKILLS_DIR>` in the block, so later sessions find it.

It writes an OLake block to the project's `AGENTS.md` (and makes `CLAUDE.md` import it), so later
questions in that folder load the skills even when they do not say "OLake".

## 4. Start

Load the skill for the user's request and follow it:

| Task | Plugin | Skill folder |
| --- | --- | --- |
| Run OLake with the CLI or Docker (a POC, a sync) | `olake-go` | `olake-go/skills/olake-protocol/` |
| Install, configure or upgrade the OLake UI with docker compose | `olake-ui` | `olake-ui/skills/olake-ui-deploy/` |
| Create sources, destinations and jobs, or run syncs, in the OLake UI or its API | `olake-ui` | `olake-ui/skills/olake-ui-manage/` |
| Deploy OLake on Kubernetes with the Helm chart | `olake-helm` | `olake-helm/skills/olake-helm-deploy/` |
| An error, a failed run or a pasted log | `olake-go` | `olake-go/skills/olake-troubleshoot/` |

## Rules

- Ask before installing anything or writing to the user's files.
- Write secrets as placeholders (`<PASSWORD>`, `<SECRET_KEY>`). Never print them back.
- Confirm before anything that deletes data: `clear-destination`, `docker compose down -v`, dropping a
  slot or a table.
