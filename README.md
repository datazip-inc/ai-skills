# ai-skills

Agent skills for [OLake](https://github.com/datazip-inc/olake-go), written in the open
[`SKILL.md`](https://agentskills.io) format used by Claude Code, Cursor, Codex, Cortex Code and others.

With these skills your agent runs OLake end to end: deploy, connect a source, configure a destination,
sync, verify and troubleshoot. It writes the configs, runs the OLake Docker images, and reads short
summaries of the logs instead of the whole output.

## Install

Pick one. Each needs only `docker`, `bash` and `python3` on the machine.

| Agent | Install |
| --- | --- |
| Claude Code | `/plugin marketplace add datazip-inc/ai-skills`, then `/plugin install olake-go@olake-ai-skills` |
| Cursor, Codex, Copilot, Cortex Code and other `SKILL.md` agents | `npx skills add datazip-inc/ai-skills` |
| Any agent, no install | `git clone https://github.com/datazip-inc/ai-skills && cd ai-skills`, then start the agent there. `AGENTS.md` (and `CLAUDE.md`) point it to the skills. |
| Any agent that can fetch URLs | Ask it: "Install the OLake skills from https://github.com/datazip-inc/ai-skills" |

The Claude Code plugin also adds `/olake-poc` and `/olake-debug`, and a prompt hook that points the agent
to `olake-protocol` the first time a prompt mentions OLake, or Iceberg or Parquet with a source or a sync.

## Use

Ask your agent, for example:

- "Set up OLake to replicate my Postgres to Iceberg with a REST catalog on MinIO."
- "Run a CDC sync from MySQL to Parquet on S3 and check the row counts."
- "My OLake sync failed, here is the log: ..."

In Claude Code, `/olake-poc postgres to iceberg` starts the POC flow, and `/olake-debug <log>` finds why a
run failed.

The skills write secrets as placeholders, never print them, and ask before anything that deletes data.

## Skill map

One folder per OLake product, each a plugin: `olake-go/` for the
[olake](https://github.com/datazip-inc/olake) engine, `olake-ui/` for
[olake-ui](https://github.com/datazip-inc/olake-ui) and `olake-helm/` for
[olake-helm](https://github.com/datazip-inc/olake-helm); the last two are placeholders until their
skills land, and get their own `.claude-plugin/plugin.json` then. A product folder
holds its skills under `skills/<group>/<skill-name>/`, next to its `.claude-plugin/`, `commands/` and
`hooks/`.

| Folder | Skill | What it does |
| --- | --- | --- |
| `olake-go/skills/olake-protocol/` | `olake-protocol` | Base skill: spec, check, discover, sync, clear and verify for any source and destination |
| `olake-go/skills/drivers/olake-driver-abstract/` | `olake-driver-abstract` | Shared source behaviour: sync modes, backfill, CDC, incremental, prerequisites |
| `olake-go/skills/drivers/olake-driver-postgres/` | `olake-driver-postgres` | Postgres source |
| `olake-go/skills/drivers/olake-driver-mysql/` | `olake-driver-mysql` | MySQL source |
| `olake-go/skills/drivers/olake-driver-mongodb/` | `olake-driver-mongodb` | MongoDB source |
| `olake-go/skills/drivers/olake-driver-mssql/` | `olake-driver-mssql` | SQL Server source |
| `olake-go/skills/drivers/olake-driver-oracle/` | `olake-driver-oracle` | Oracle source |
| `olake-go/skills/drivers/olake-driver-db2/` | `olake-driver-db2` | DB2 source |
| `olake-go/skills/drivers/olake-driver-s3/` | `olake-driver-s3` | S3 source |
| `olake-go/skills/drivers/olake-driver-kafka/` | `olake-driver-kafka` | Kafka source |
| `olake-go/skills/destination/olake-destination-abstract/` | `olake-destination-abstract` | Shared writer behaviour: normalization, partitioning, writer errors |
| `olake-go/skills/destination/olake-destination-iceberg/` | `olake-destination-iceberg` | Iceberg destination: catalogs, storage, deletes |
| `olake-go/skills/deploy/olake-deploy-docker-compose/` | `olake-deploy-docker-compose` | Run OLake locally with docker compose |
| `olake-go/skills/deploy/olake-deploy-helm/` | `olake-deploy-helm` | Run OLake on Kubernetes with the Helm chart |
| `olake-go/skills/olake-troubleshoot/` | `olake-troubleshoot` | Logs, stage triage, error to fix |

`olake-go/skills/features/` holds cross-cutting feature skills, and `olake-go/skills/experimental/` holds skills for features
that are on `staging` and not yet released.

## Contributing

1. Copy `template/SKILL.md.tmpl` to `olake-go/skills/<group>/<skill-name>/SKILL.md`. The folder name must match
   `name` in the frontmatter.
2. Add the skill path to `olake-go/.claude-plugin/plugin.json` once it is written. Drafts (`TODO` in
   `description`) stay out of it, so they do not ship. Then run `python tools/gen_matrix.py` to add it
   to `olake-go/skills/olake-protocol/references/compatibility-matrix.md`; never edit that file by hand.

`olake-go/OLAKE_VERSION` is the one
[OLake release](https://github.com/datazip-inc/olake/releases) every skill is verified against.
It ships with the plugin and is the default image tag of `run_sync.sh`. No skill carries its own
version, and nobody bumps it by hand: `.github/workflows/olake-bump.yml` runs on each OLake release
(an `olake-release` `repository_dispatch`, daily as a fallback) and calls
`python tools/bump_olake.py`. It writes the new tag, rewrites olake links in `olake-go/**/*.md`,
regenerates the references and the matrix, adds a CHANGELOG entry and commits straight to master.
Every olake PR either links the ai-skills PR that updates the skills for it or ticks N/A (olake's AI
skills check); the bump holds until every linked ai-skills PR since the current version is merged.
`validate.py` fails on any olake link at another tag.
3. Run the checks:

   ```bash
   pip install -r tools/requirements.txt
   python tools/validate.py
   python tools/gen_matrix.py --check
   python tools/check_links.py
   ```
