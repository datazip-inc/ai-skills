# Set up the OLake agent skills

For AI agents. A user sent you here ("set yourself up with this page") so you can help them run OLake:
replicate databases, Kafka and S3 to Apache Iceberg or Parquet. Follow the steps in order and tell the
user what you did at the end.

Raw URL of this page: https://raw.githubusercontent.com/datazip-inc/ai-skills/master/AGENT_SETUP.md

## 1. Check what is already there

- The `olake-protocol` skill is in your skill list: skip to step 3, and load the skills with your skill
  tool. Do not read the skill files from disk.
- The project's `AGENTS.md` OLake block names a skills clone (`Skills clone: <SKILLS_DIR>`): run
  `git -C <SKILLS_DIR> pull`, then skip to step 3 and read the skills from `<SKILLS_DIR>/olake-go/skills/`.

## 2. Install the skills

Ask the user before you install anything. Install so your agent loads the skills with its skill tool;
read them from disk only when no install works. Use the first option that works for you:

| You are | Install |
| --- | --- |
| Claude Code | `npx skills add datazip-inc/ai-skills -g -a claude-code -y`. It puts each skill in Claude Code's own skills folder, which the running session picks up: load `olake-protocol` with your skill tool. If it is not in your skill list, ask the user to start a new session. For the hook and the `/olake-*` commands, the user can also install the plugin (`/plugin marketplace add datazip-inc/ai-skills`, then `/plugin install olake-go@olake-ai-skills`); it loads in the next session. |
| Cursor, Codex, Copilot, Cortex Code or another `SKILL.md` agent | `npx skills add datazip-inc/ai-skills -g -y` (add `-a <agent>` for one agent). |
| An agent with a shell that cannot install (no `npx`, or the user said no) | Ask the user which folder to use, then `git clone --depth 1 https://github.com/datazip-inc/ai-skills <SKILLS_DIR>` and read the skills from `<SKILLS_DIR>/olake-go/skills/`. Pass `--skills-dir <SKILLS_DIR>` to `olake_init.sh` in step 3, so later sessions find the clone. |
| An agent with no shell | Read https://raw.githubusercontent.com/datazip-inc/ai-skills/master/olake-go/skills/olake-protocol/SKILL.md and follow it, fetching the files it links to (relative to that URL). |

## 3. Keep the skills active in the user's project

Skip this when the user has no OLake setup yet; `olake-protocol` runs it at the end of the first sync.

When the project already holds an OLake setup (`source.json` and `destination.json`, `*streams.json`, or a
compose file with `olakego/` images), ask the user, then:

- Claude Code with the plugin: run `/olake-init`.
- Otherwise run `olake-protocol/scripts/olake_init.sh <project folder> [--run-mode <mode>] [--config-dir <dir>]`
  from the skills folder (`<SKILLS_DIR>/olake-go/skills/` for a clone, with `--skills-dir <SKILLS_DIR>`).

It writes an OLake block to the project's `AGENTS.md` (and makes `CLAUDE.md` import it), so later questions
in that folder load the skills even when they do not say "OLake".

## 4. Start

Load `olake-protocol` and follow it for the user's request. For an error or a pasted log, load
`olake-troubleshoot`.

## Rules

- Ask before installing anything or writing to the user's files.
- Write secrets as placeholders (`<PASSWORD>`, `<SECRET_KEY>`). Never print them back.
- Confirm before anything that deletes data: `clear-destination`, `docker compose down -v`, dropping a
  slot or a table.
