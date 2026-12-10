# olake-go

Agent skills for [OLake](https://olake.io): replicate Postgres, MySQL, MongoDB, SQL Server, Oracle, Db2,
Kafka and S3 to Apache Iceberg or Parquet, then verify and troubleshoot the run. Your agent writes the
OLake configs, runs the OLake Docker images, and reads short summaries of the logs instead of the whole
output.

Full guide, install options for other agents and the skill map:
[datazip-inc/ai-skills](https://github.com/datazip-inc/ai-skills#readme).

## Install

In Claude Code:

```bash
claude plugin marketplace add datazip-inc/ai-skills
claude plugin install olake-go@olake-ai-skills
```

Other `SKILL.md` agents (Cursor, Codex, Copilot, Cortex Code): `npx skills add datazip-inc/ai-skills`.

## What it adds

- Skills: `olake-protocol` (entry: check, discover, sync, verify), `olake-troubleshoot`, and the driver and
  destination skills.
- Commands: `/olake-poc <source> to <destination>`, `/olake-debug <log>`, `/olake-init`.
- Hooks (`UserPromptSubmit`, `SessionStart`): point the agent to `olake-protocol` when a prompt is about
  OLake, or when the working folder holds an OLake setup.

Needs `docker`, `bash` and `python3` on the machine.

## What it runs, reads and sends

- **Runs** the `olakego/source-<driver>` Docker images, and the local stacks in the skills (for example
  a REST catalog and MinIO), only when you ask for a sync or a POC.
- **Reads** file names in the working folder to find an OLake setup (`source.json`, `destination.json`,
  `*streams.json`, compose files with `olakego/` images). The hooks never read config values.
- **Writes** OLake configs where you ask, and an OLake block to the project's `AGENTS.md` / `CLAUDE.md`
  (and `.cursor/rules/olake.mdc`) only when you run `/olake-init`.
- **Fetches**, at most once a day, the published skills version from
  `https://raw.githubusercontent.com/datazip-inc/ai-skills/master/olake-go/OLAKE_VERSION` (3 s timeout,
  nothing is sent) to say when newer skills are out. The hooks and `run_sync.sh` make this request.
- **Sends** nothing else. The OLake images send OLake's own anonymous usage stats; set
  `TELEMETRY_DISABLED=true` on the containers to turn them off.

Secrets in configs are written as placeholders and never printed back. The skills ask before anything
that deletes data.

## License

Apache-2.0, see [LICENSE](../LICENSE).
