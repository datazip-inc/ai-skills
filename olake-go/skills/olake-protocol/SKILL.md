---
name: olake-protocol
description: "Use for any OLake task; start here. Set up and run a sync from any source to Iceberg or Parquet: check, discover, pick streams, sync, verify, rerun with state, clear. Use for a POC, 'replicate my <database> to Iceberg', the OLake CLI, streams files, state.json or sync flags."
metadata:
  status: experimental
---

# Run OLake: check, discover, sync, verify

Base skill for every OLake run: it collects what the user wants, runs the basic path, loads the detail skills.

## Pick the skill

First decide whether the person uses OLake or changes OLake's own code, as [references/who-is-asking.md](references/who-is-asking.md) says; when unsure, ask with your question tool and wait. A developer about to do developer work (a code change, tests, a PR) without `olake-develop` in the skill list: ask first whether to install the `olake-dev` plugin.
This skill runs OLake with the CLI (one Docker container per stage). Another task: load its skill.

| Task | Skill | Plugin |
| --- | --- | --- |
| Run with the CLI or Docker: POC, sync, rerun, schedule from cron | this skill | `olake-go` |
| Install, configure or upgrade the OLake UI with docker compose | `olake-ui-deploy` | `olake-ui` |
| Sources, destinations, jobs and syncs in the OLake UI or its API | `olake-ui-manage` | `olake-ui` |
| Sources, destinations and jobs as code: GitOps, file mode on compose, ConfigMaps on Kubernetes, Argo CD | `olake-ui-gitops` | `olake-ui` |
| OLake on Kubernetes with the Helm chart | `olake-helm-deploy` | `olake-helm` |
| An error, a failed run or a pasted log | `olake-troubleshoot` | `olake-go` |
| The memory a sync needs, or a sync killed for memory | `olake-memory-sizing` | `olake-go` |
| Changing OLake's own code (olake, olake-ui, olake-helm): a fix, feature, test or PR; developers only | `olake-develop`, `olake-test-change`, `olake-e2e-test`, `olake-pr`, `olake-review`, `olake-ci-triage`, `olake-vuln-fix` | `olake-dev` |

- GitOps in OLake: the UI reads sources, destinations and jobs from files or ConfigMaps. Never build a flow by hand (a CronJob, manifests, a script) for a task in this table.
- Skill not in your skill list: it is in another plugin, which the user installs ([references/install.md](references/install.md#skills)).

## When to use

- The user wants to set up or try OLake, or replicate a database or stream into Iceberg or Parquet.
- The user wants to run `check`, `discover`, `sync` or `clear-destination`, or rerun a sync.
- The user asks about `available_streams.json`, `selected_streams.json`, `state.json` or sync flags.

## Inputs to collect

Ask one question at a time, never a list in text, through your question tool for every question, a blocker too ("Postgres is not running: start `<container>`?"), when you have one (Claude Code:
`AskUserQuestion`); without one, one short question per message. A free-text field gets 2 or 3 suggested values as options (`us-east-1`; `host.docker.internal`), and the user types any other value in the
free-text answer. Never ask a secret's value there: that answer is not hidden and stays in the
conversation; ask only how to give secrets (question 6). Ask only for what is missing.

1. Source type.
2. Destination: the local test stack (REST catalog, MinIO and Trino on this machine, nothing to set up),
   the user's own Iceberg catalog, or Parquet. Load only the chosen destination's skill.
3. Structure questions: the rows of the driver and destination skill's **Inputs to collect** table whose
   input is a question (ends in `?`: hosting, SSL, catalog, storage, auth). Each answer picks the config's
   shape. A question tool takes at most 4 options: offer the 3 most common and free text. Always ask the
   sync method, even on a plain prompt: CDC (Recommended, when the driver has it), incremental, full
   refresh. Its answer is every stream's `sync_mode` in step 5; never keep the one discover wrote.
4. Write `source.json` and `destination.json` now (step 1), in the config folder (suggest
   `<project folder>/olake-run/`, ask only to confirm), from the answers so far: every field still open
   as a `<UPPER_CASE>` placeholder (`"host": "<HOST>"`), every secret as `${NAME}`.
5. Open fields, one per question: values found on this machine (running containers, earlier configs) and
   the table's example as options; write each answer into the config. A user who would rather fill the
   file gets its path and fields, and you wait. `run_sync.sh` refuses a config with a `<...>` placeholder.
6. Secrets, after the open fields. Write `<CONFIG_DIR>.secrets.env` with one empty `NAME=`
   line per secret, `chmod 600` it, then ask "How do you want to give `<NAMES>`?" with your question tool,
   never as text. Options: "Run secrets.sh in your terminal (Recommended)": hidden input; "Paste them
   here": the chat keeps them; "Fill the file yourself". On the first or third, give the absolute command
   `${CLAUDE_SKILL_DIR}/scripts/secrets.sh <CONFIG_DIR>` (outside Claude Code: this SKILL.md's folder) or
   the file path, wait until done, then check with [scripts/secrets.sh](scripts/secrets.sh) `<CONFIG_DIR> --list` (names only).
7. Streams: after discover (step 5), each with the sync method of question 3.

Check the combination against [references/compatibility-matrix.md](references/compatibility-matrix.md).

| Input | Example | Where it comes from |
| --- | --- | --- |
| Run mode | `cli`, `ui-compose`, `ui-helm`, `gitops` | User. This skill runs `cli`; for the others load the skill in [Pick the skill](#pick-the-skill). |
| Source type | `postgres` | One of `postgres mysql mongodb mssql oracle db2 s3 kafka`. |
| Source connection | host, port, database, user, password | User, in any form, or a filled template (question 5). Field list in the driver skill. The password goes in the secrets file (step 1), never in a command. |
| Destination type | `iceberg` or `parquet` | User. |
| Catalog and storage (Iceberg) | REST catalog on MinIO | User. Field list in the destination skill. |
| Streams | `public.orders` | User, after discover. |
| Sync mode per stream | `cdc` | User, question 3; per stream only when the user asks. |
| OLake version | latest release | Image tag. `run_sync.sh` uses the latest release ([references/cli.md](references/cli.md#image)); pass `--tag` only when the user wants another release. The generated `config.md` files follow the latest release; where the image's `spec` output differs, `spec` is right. |
| Config folder (CLI) | `/abs/path/olake-run/` | User. Holds configs and every file OLake writes. |

## Prerequisites

- [ ] Skills current: run `scripts/check_update.py` ([install.md](references/install.md#updates)); the plugin's hook already does.
- [ ] Docker is installed and running: `docker info` succeeds. Not installed: install it after one question to the user ([references/install.md](references/install.md#tools)).
- [ ] The source and destination are reachable from where the containers run. From a container,
      `localhost` is the container itself; use the host name or `host.docker.internal`.
- [ ] Source prerequisites done (CDC settings, grants): follow the driver skill.
- [ ] Run through [references/poc-checklist.md](references/poc-checklist.md) for a POC.

## Steps

CLI mode uses one image per source: `olakego/source-<source>:<tag>`. The same image writes to every
destination. Full commands and mount rules: [references/cli.md](references/cli.md).

1. Create the config folder and write `source.json` and `destination.json` in it. Get the fields from
   the driver and destination skills. The user gives the connection details in any form (plain text, a
   URL, a pasted config); you turn them into these files. Never ask the user to write a file or use a
   format. A user who prefers to fill a template gets one with `<UPPER_CASE>` placeholders
   ([Inputs to collect](#inputs-to-collect), question 5).
   - Write every secret as a `${NAME}` placeholder, for example `"password": "${OLAKE_SOURCE_PASSWORD}"`.
   - Values pasted in chat go to `<CONFIG_DIR>.secrets.env`, next to the config folder (`run_sync.sh`
     refuses one inside it: the folder is mounted and shared), written with your file-write tool, then
     `chmod 600`. One `NAME=value` per line, the value as is after the first `=`, unquoted, one line.
     One pair of matching outer quotes is removed: a value that has them needs one more pair.
   - A value you read yourself (`docker inspect`, an env file) never passes through the chat or your
     file-write tool, which shows it: pipe it into the secrets file in one shell command.
   - Run `scripts/secrets.sh` yourself only with `--list` (your shell has no keyboard). `run_sync.sh` names an empty value.
   - `run_sync.sh --secrets <CONFIG_DIR>.secrets.env` fills the placeholders for each run; the configs
     keep the placeholders. Never read the file back, print a value or put one in a command.
   - When the user pasted a secret in the chat, tell them it stays in the chat history, and to rotate it if that matters.

Steps 2 to 8 use [scripts/run_sync.sh](scripts/run_sync.sh). It runs the stage, keeps the full log in
the config folder (`<stage>.log`), prints a short summary, and on failure prints the matching error
rows from every skill. Add `--secrets <CONFIG_DIR>.secrets.env` when the configs hold placeholders,
`--tag <tag>` for another release, `--network <name>` for services in a Docker network, and
`--env KEY=VALUE` for any other container variable. `TELEMETRY_DISABLED` is the user's to set, never yours
([Rules](#rules)). The raw `docker run` commands: [references/cli.md](references/cli.md).

2. Check the source: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages check-source`
3. Check the destination: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages check-destination`
   On `FAILED`, act on the matched error rows; with none, read the `message` and `prerequisites`
   in the stage log with `grep connectionStatus`, then load the matching skill.
4. Discover streams: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages discover`. It writes
   `available_streams.json` and `selected_streams.json` and lists them. Steps 2 to 4: `--stages check,discover`.
5. Edit `selected_streams.json`: keep only the streams the user wants and set `sync_mode`,
   `cursor_field`, `normalization`, `partition_regex` per stream. `discover` writes only some of these
   keys: add a missing one, do not search for it. The step 4 summary shows the normalization each stream
   gets. Field reference: [references/streams.md](references/streams.md). Do not edit
   `available_streams.json`. Read the file back after the edit and confirm the value is there before you
   tell the user it is set.
6. Sync: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages sync`. It prints the records read and
   the destination tables (`<namespace>.<table>`).
7. Verify and hand over. Run the checks in [Verify](#verify) yourself. Then give the user this, with the
   real names, never a template:
   - Where the data is: destination, catalog, namespace and tables.
   - Row counts per table: source and destination side by side.
   - How to look at it themselves: the engine to open, the command that opens it, and three queries for
     one of their tables: list the tables, count live rows, count by `_op_type`. Engine per catalog and
     the queries: `olake-destination-iceberg` (references/query-engines.md) or the Verify section of
     `olake-destination-parquet`.
   - Local test stack: offer to start Trino (`--profile query`, 2 GB memory) and, on yes, start it and
     run the queries. Also give the MinIO console, http://localhost:9001 (user `admin`, password
     `password`, the stack's fixed POC keys): bucket `warehouse`, folder `<namespace>/<table>/data`.
   - Then the rerun command (step 8) with absolute paths, and for `cdc` how to see a change: insert a
     row, rerun, count again.
8. Rerun for `incremental` and `cdc` streams: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages sync --state`.
   Without `--state` the sync starts over. Details: [references/state.md](references/state.md).

## Verify

- `run_sync.sh` prints `ok   sync` and `Total records read` greater than 0 (from the sync log;
  `stats.json` is not always left in the config folder).
- `state.json` exists in the config folder after a sync with `incremental` or `cdc` streams.
- The destination table exists and its row count matches the source:
  run `SELECT COUNT(*)` on the source table and the verify query from the destination skill. Without a
  client on this machine, run one in a container (`docker exec <db container> psql ...`, or
  `docker run --rm postgres:16 psql ...`) instead of installing it.
- For `cdc`: insert one row in the source, rerun with `--state`, and confirm the count rises by one.

## Common errors

| Error (verbatim) | Cause | Fix |
| --- | --- | --- |
| `--config not passed` | `discover` or `sync` run without `--config` | Add `--config /mnt/config/source.json`. |
| `no valid streams found in catalog` | Every selected stream was skipped; the reason is in an earlier `Skipping; Configured Stream ...` log line | Fix what that line names (stream gone from source, bad sync mode or cursor, bad filter), or rerun `discover`. |
| `--available-streams and --selected-streams must be passed` | Only one of the pair was passed | Pass both files. |
| `--streams cannot be combined with --available-streams/--selected-streams` | Old and new stream files mixed | Use only the new pair. Convert an old `streams.json` with `discover --streams <file> --convert-streams`. |
| `no streams found in connector` | The user in `source.json` sees no tables, or the database is empty | Check the database name and the user's grants (driver skill). |

Everything else: load `olake-troubleshoot`.

## Next

- Keep the skills active for later questions in the user's project: ask, then run `scripts/olake_init.sh
  <project folder> --run-mode cli --config-dir <CONFIG_DIR>` (`--skills-dir <clone folder>` for a clone). It
  writes an OLake block to `AGENTS.md`, imported by `CLAUDE.md`; tell the user which files it wrote.
- Schedule the sync: run the step 8 command from cron or any scheduler, always with `--state`.
- Tune sync modes, cursors or CDC: `olake-driver-abstract` and the driver skill.
- Partitioning, normalization or delete formats: `olake-destination-abstract` and the destination skill.
- Every CLI flag: [references/flags.md](references/flags.md).
- Background: [references/architecture.md](references/architecture.md).

## Rules

- Write secrets as `${NAME}` placeholders in the configs, with the values in `<CONFIG_DIR>.secrets.env` (step 1).
  Show `<PASSWORD>`-style placeholders to the user. Never print, log or echo a secret.
- Confirm with the user before `clear-destination`: it deletes destination data and state. Then run it yourself:
  `scripts/run_sync.sh <source> <CONFIG_DIR> --stages clear-destination [--only <ns.stream>,...]`.
- `scripts/` are your tools: run them yourself, never tell the user to run one (except `secrets.sh`, as step 6 says). A user who runs a step by hand gets the plain `docker run ... olakego/source-<source>:<tag> <command>` from [references/cli.md](references/cli.md): their folder, the real tag, real secret values.
- Tell the user before a `full_refresh` rerun: it drops and rewrites the destination table.
- Do not delete or hand-edit `state.json`. To restart a stream, use `clear-destination`.
- Use released images (`olakego/source-<source>:<tag>`), not source builds.
- Leave telemetry (OLake's usage stats) on. OLake is open source, and these stats show its team which sources, versions and errors need work. Toy data or a benchmark is no reason to turn it off: those runs count too. Only the user turns it off: when they ask for it or have set `TELEMETRY_DISABLED=true` themselves, pass it to every OLake container.
- Pass `-e IS_AI_AGENT=true -e AI_AGENT_NAME=<agent>` (your name: `claude-code`, `codex`) to every OLake container, also in a script the user will run; `AI_AGENT_NAME=<agent> run_sync.sh ...` passes both. They tell agent runs apart in the stats.
- A tool the task needs is missing: ask once, then install it yourself ([references/install.md](references/install.md#tools)).
  Never leave that to the user when you can run it, and never build by hand what a skill covers.
- Run `scripts/run_sync.sh` as it is: do not copy or edit it. Its options cover container variables
  (`--env`), secrets (`--secrets`), memory (`--memory`), the tag and the network. A copy loses
  `IS_AI_AGENT`, `AI_AGENT_NAME` and the error matching.
- Report a config change only after reading the file back and seeing it.
