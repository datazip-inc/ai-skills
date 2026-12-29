# OLake

Skills that let Claude run [OLake](https://olake.io), an open-source tool that copies data into Apache Iceberg or Parquet.
The source can be Postgres, MySQL, MongoDB, SQL Server, Oracle, Db2, Kafka or S3.
Claude asks for the connection details, writes the OLake configs, runs the OLake Docker images, compares the row counts on both sides, and finds the cause when a run fails.

## Install

In Claude Code 2.1.275 or later:

```text
/plugin install olake-go --marketplace datazip-inc/ai-skills
```

## Try it

- "Set up OLake on this laptop and replicate my Postgres to Iceberg."
- "Run a CDC sync from MySQL to Parquet on S3 with OLake and check the row counts."
- "My OLake sync failed, here is the log: ..."

| Command | What it does |
| --- | --- |
| `/olake-go:olake-poc postgres to iceberg` | Sets up a first sync from a source to a destination and checks the data |
| `/olake-go:olake-debug <log file>` | Finds why a check, discover or sync failed |
| `/olake-go:olake-init` | Adds an OLake section to the project's `AGENTS.md`, so later OLake questions in that folder use these skills |

## What you need

- Docker, `bash` and `python3` 3.9 or newer.
- A source that your machine can reach.
- A destination. If you have none, Claude can start a test Iceberg catalog and MinIO on your machine.

## What it runs, writes and sends

**Runs**

- The OLake image for your source, `olakego/source-<source>`, for each check, discover and sync.
- For a local test: MinIO, Postgres, an Iceberg REST catalog and Trino, in Docker.
- Read-only queries on a Postgres source to check that it is ready, and row counts on both sides after a sync. It uses the `postgres` image when you have no `psql`.
- The SQL that prepares a source for change data capture, such as a replication slot, only when you agree.
- The installer of a missing tool, such as Docker or `duckdb`. Claude asks first.
- A hook, `hooks/route_prompt.py`, at session start and on each prompt. It tells Claude which OLake skill to load when the prompt mentions OLake or holds an OLake log, or when the folder holds an OLake setup. It reads the prompt, the file names up to two folders deep, and compose files and `AGENTS.md` for OLake markers. It does not read your connection configs.

**Writes**

- Configs, logs, stream lists and sync state, in the folder you choose.
- Your passwords, in a file next to that folder that only you can read. The configs hold placeholders instead.
- An OLake section in `AGENTS.md`, `CLAUDE.md` and `.cursor/rules/olake.mdc`, only when you say yes or run `/olake-go:olake-init`.
- When you agree to a memory test: your selected tables once more, as test tables that it drops again (the files of Iceberg test tables stay in your storage), and `memory_test.log` next to your configs.
- Small marker files in the temp folder and in `~/.cache/olake-skills`, so the hook does not repeat itself.

**Connects to**

- Your source and your destination, from the OLake container. Rows go straight from one to the other. Claude sees what the commands print, such as table names, row counts and errors.
- Docker Hub, for the images.
- `api.github.com`, for the newest OLake release number.
- `github.com`, `raw.githubusercontent.com` and `api.github.com`, for the sizes and the changed code of a release when you ask how much memory a sync needs.
- `api.github.com`, at most once a day, to see whether these skills changed. A plugin installed from Claude's plugin directory skips this check, and `OLAKE_SKILLS_UPDATE_CHECK=off` turns it off.
- `analytics.olake.io`, where the OLake image sends usage stats (next section).

Claude asks before it clears a destination, drops a replication slot or deletes the test stack's data.

## Usage stats

The OLake image sends usage stats to `analytics.olake.io`, which forwards them to Mixpanel:

- a random install ID, the OLake version, your operating system and CPU count
- your public IP address and its city, region and country, looked up at `api.ipify.org` and `ipinfo.io`
- the source, destination and catalog types, the number of streams per sync mode, the sync result, and the rows and bytes read
- the kind of error when a run fails, and its text with addresses, user names, passwords and values masked
- whether an AI agent started the run

OLake is open source, and these stats show its team which sources, versions and errors need work. Claude leaves them on, and turns them off only when you ask.

To turn them off, set `TELEMETRY_DISABLED=true` in the shell you start Claude Code from, or ask Claude to run OLake without usage stats.

## When something goes wrong

- Run `/olake-go:olake-debug` with the log, or ask why the sync failed. Claude matches the log against known OLake errors and their fixes.
- `Cannot connect to the Docker daemon`: start Docker.
- OLake cannot reach a database on your own machine: use `host.docker.internal` as the host, not `localhost`.
- Documentation: https://olake.io/docs
- Bugs and questions: https://github.com/datazip-inc/ai-skills/issues

## Related plugins

`olake-ui` sets up and uses the OLake web UI, and `olake-helm` runs OLake on Kubernetes.
For Cursor, Codex and other agents, see [datazip-inc/ai-skills](https://github.com/datazip-inc/ai-skills#install).

## Privacy and license

[Privacy policy](https://olake.io/privacy-policy).
Apache-2.0, see [LICENSE](https://github.com/datazip-inc/ai-skills/blob/master/LICENSE).
