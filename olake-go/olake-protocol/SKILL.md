---
name: olake-protocol
description: "Start here for anything OLake. Set up and run a sync from any source to Iceberg or Parquet with the CLI, OLake UI, Kubernetes or GitOps: check, discover, streams, sync, verify, rerun, clear. Use for a POC, 'replicate my <database> to Iceberg', the OLake CLI, streams files, state.json or sync flags."
metadata:
  status: experimental
---

# Run OLake: check, discover, sync, verify

Base skill for every OLake run. It collects what the user wants, picks the run mode, runs the CLI
path itself and hands the other modes to their deploy and job skills. The source and destination
skills give the fields and rules in every mode.

## When to use

- The user wants to set up or try OLake, or replicate a database or stream into Iceberg or Parquet.
- The user wants to run `check`, `discover`, `sync` or `clear-destination`, or rerun a sync.
- The user asks about `available_streams.json`, `selected_streams.json`, `state.json` or sync flags.
- The user wants OLake UI, OLake on Kubernetes or OLake jobs in git, and has not named a skill.

## Inputs to collect

Ask only for what is missing, in one turn. Check the combination against
[references/compatibility-matrix.md](references/compatibility-matrix.md) before going further.

| Input | Example | Where it comes from |
| --- | --- | --- |
| Run mode | `cli`, `ui-compose`, `ui-helm`, `gitops` | User. Default `cli` for a first try or a POC. See [Run modes](#run-modes). |
| Source type | `postgres` | One of `postgres mysql mongodb mssql oracle db2 s3 kafka`. |
| Source connection | host, port, database, user, `<PASSWORD>` | User. Field list in the driver skill. |
| Destination type | `iceberg` or `parquet` | User. |
| Catalog and storage (Iceberg) | REST catalog on MinIO | User. Field list in the destination skill. |
| Streams | `public.orders` | User, after discover. |
| Sync mode per stream | `cdc` | User. Default `full_refresh` if the user has no preference. |
| OLake version | latest release | Image tag. Look up the latest release (see [references/cli.md](references/cli.md#image)) and pin it, not `latest`, for anything beyond a first try. |
| Config folder (CLI) | `/abs/path/olake-run/` | User. Holds configs and every file OLake writes. |

## Run modes

| Run mode | When | Skills, in order | Plugin |
| --- | --- | --- | --- |
| `cli` | First try, POC, a script or cron runs the sync | This skill: [Steps](#steps) | `olake-go` |
| `ui-compose` | OLake UI on one machine (laptop, server, VM) | `olake-ui-deploy`, then `olake-ui-manage` | `olake-ui` |
| `ui-helm` | OLake UI on Kubernetes (EKS, GKE, AKS, kind) | `olake-helm-deploy`, then `olake-ui-manage` | `olake-helm`, `olake-ui` |
| `gitops` | Sources, destinations and jobs kept in git | `olake-ui-deploy` or `olake-helm-deploy` with GitOps on, then `olake-ui-gitops` | `olake-ui`, plus `olake-helm` on Kubernetes |

- `olake-ui-manage` drives the UI through its API by default. When the user wants to click, give
  the steps from its "In the UI" section instead; without that skill, use
  [references/ui.md](references/ui.md).
- In every mode, load the driver and destination skills for the fields, prerequisites and errors.
  The per-stream keys are the same in `selected_streams.json`, a UI job and a GitOps manifest:
  `sync_mode`, `cursor_field`, `normalization`, `partition_regex`, `append_mode`, `update_type`.
  Decide them with `olake-driver-abstract` and `olake-destination-abstract` before the job is created.
- A skill for the chosen mode is not installed: tell the user to install its plugin, for example
  `/plugin install olake-ui@olake-ai-skills` and `/plugin install olake-helm@olake-ai-skills`, or
  `npx skills add datazip-inc/ai-skills` on other agents. Do not switch to another mode silently.
- Moving from `cli` to another mode: reuse the values of `source.json`, `destination.json` and
  `selected_streams.json` in the source, destination and job of that mode.
- Testing an OLake code change from branches, not released OLake: `olake-e2e-test`, in the
  `olake-dev` plugin.

## Prerequisites

For `cli`. The other modes list theirs in their deploy skill.

- [ ] Docker is installed and running: `docker info` succeeds.
- [ ] The source and destination are reachable from where the containers run. From a container,
      `localhost` is the container itself; use the host name or `host.docker.internal`.
- [ ] Source prerequisites done (CDC settings, grants): follow the driver skill.
- [ ] Run through [references/poc-checklist.md](references/poc-checklist.md) for a POC.

## Steps

These steps are the `cli` mode. For the other modes, follow the skills in [Run modes](#run-modes);
steps 1 and 5 still say where the field values come from.

CLI mode uses one image per source: `olakego/source-<source>:<tag>`. The same image writes to every
destination. Full commands and mount rules: [references/cli.md](references/cli.md).

1. Create the config folder and write `source.json` and `destination.json` in it. Get the fields from
   the driver and destination skills. Use `<PASSWORD>` placeholders and ask the user to fill them in.

Steps 2 to 7 use [scripts/run_sync.sh](scripts/run_sync.sh). It runs the stage, keeps the full log in
the config folder (`<stage>.log`), prints a short summary, and on failure prints the matching error
rows from every skill. Add `--tag <tag>` and, for services in a Docker network, `--network <name>`.
The raw `docker run` commands: [references/cli.md](references/cli.md).

2. Check the source: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages check-source`
3. Check the destination: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages check-destination`
   On `FAILED`, act on the matched error rows; with none, read the `message` and `prerequisites`
   in the stage log with `grep connectionStatus`, then load the matching skill.
4. Discover streams: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages discover`. It writes
   `available_streams.json` and `selected_streams.json` and lists the selected streams.
   Steps 2 to 4 in one call: `--stages check,discover`.
5. Edit `selected_streams.json`: keep only the streams the user wants and set `sync_mode`,
   `cursor_field`, `normalization`, `partition_regex` per stream. Field reference:
   [references/streams.md](references/streams.md). Do not edit `available_streams.json`.
6. Sync: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages sync`. It prints the records read.
7. Rerun for `incremental` and `cdc` streams: `scripts/run_sync.sh <source> <CONFIG_DIR> --stages sync --state`.
   Without `--state` the sync starts over. Details: [references/state.md](references/state.md).

## Verify

- The sync log ends without a `fatal` or `error` line, and `stats.json` in the config folder shows
  `Synced Records` greater than 0.
- `state.json` exists in the config folder after a sync with `incremental` or `cdc` streams.
- The destination table exists and its row count matches the source:
  run `SELECT COUNT(*)` on the source table and the verify query from the destination skill.
- For `cdc`: insert one row in the source, rerun with `--state`, and confirm the count rises by one.
- Other modes: the job run shows as succeeded (`olake-ui-manage` Verify, or the object status in
  `olake-ui-gitops`), then the same row-count check.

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

- Schedule the sync: run the step 7 command from cron or any scheduler, always with `--state`, or
  move to a UI job with a schedule (`ui-compose`, `ui-helm`).
- Tune sync modes, cursors or CDC: `olake-driver-abstract` and the driver skill.
- Partitioning, normalization or delete formats: `olake-destination-abstract` and the destination skill.
- Every CLI flag: [references/flags.md](references/flags.md).
- Background: [references/architecture.md](references/architecture.md).

## Rules

- Use `<PASSWORD>`-style placeholders in every config. Never print, log or echo secrets back.
- Confirm with the user before `clear-destination`: it deletes destination data and state for the
  selected streams.
- Tell the user before a `full_refresh` rerun: it drops and rewrites the destination table.
- Do not delete or hand-edit `state.json`. To restart a stream, use `clear-destination`.
- Never install into a Kubernetes cluster before the user confirms the kube context.
- Use released images (`olakego/source-<source>:<tag>`), not source builds.
