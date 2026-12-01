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
| Claude Code | The commands below: add the marketplace once, then install each plugin you need |
| Cursor, Codex, Copilot, Cortex Code and other `SKILL.md` agents | `npx skills add datazip-inc/ai-skills` |
| Any agent, no install | `git clone https://github.com/datazip-inc/ai-skills && cd ai-skills`, then start the agent there. `AGENTS.md` (and `CLAUDE.md`) point it to the skills. |
| Any agent that can fetch URLs | Ask it: "Install the OLake skills from https://github.com/datazip-inc/ai-skills" |

```text
/plugin marketplace add datazip-inc/ai-skills
/plugin install olake-go@olake-ai-skills            # run OLake
/plugin install olake-ui@olake-ai-skills           # run and use the OLake UI
/plugin install olake-helm@olake-ai-skills         # run OLake on Kubernetes
/plugin install olake-dev@olake-ai-skills          # test OLake code changes across repos (developers)
```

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

Each product plugin is a top-level folder that mirrors one OLake repo.
Developer tooling, which is not a product, lives under `root/`.

| Plugin | For | Contents |
| --- | --- | --- |
| `olake-go/` | Users | Run OLake: drivers, destinations, deploy, troubleshoot. Mirrors the [olake-go repo](https://github.com/datazip-inc/olake-go) layout |
| `root/olake-dev/` | Developers | `olake-e2e-test`: build olake, olake-ui and olake-helm from chosen branches, deploy them together and test a change end to end |
| `olake-ui/` | Users and developers | `olake-ui-deploy`: run the OLake UI stack with docker compose (install, settings, upgrade, tear down). `olake-ui-manage`: create sources, destinations and jobs, sync and read run logs, in the UI or through the API. `olake-ui-gitops`: manage them as code with GitOps, in file mode on docker compose or with ConfigMaps on Kubernetes |
| `olake-helm/` | Users and developers | `olake-helm-deploy`: run OLake on Kubernetes with the Helm chart (install, values for storage, encryption, access, external databases, registry, job placement and GitOps, upgrade, uninstall). Also how the worker runs a task: steps, time limits, retries, failure messages (`references/task-lifecycle.md`) |

`olake-dev` has optional settings for the local paths of the three code repos. They are only needed to test local, unpushed changes; pushed branches are fetched automatically.

Skills in `olake-go/`:

| Folder | Skill | What it does |
| --- | --- | --- |
| `olake-go/olake-protocol/` | `olake-protocol` | Base skill: spec, check, discover, sync, clear and verify for any source and destination |
| `olake-go/drivers/olake-driver-abstract/` | `olake-driver-abstract` | Shared source behaviour: sync modes, backfill, CDC, incremental, prerequisites |
| `olake-go/drivers/olake-driver-postgres/` | `olake-driver-postgres` | Postgres source |
| `olake-go/destination/olake-destination-abstract/` | `olake-destination-abstract` | Shared writer behaviour: normalization, partitioning, writer errors |
| `olake-go/destination/olake-destination-iceberg/` | `olake-destination-iceberg` | Iceberg destination: catalogs, storage, deletes |
| `olake-go/deploy/olake-deploy-docker-compose/` | `olake-deploy-docker-compose` | Run OLake locally with docker compose |
| `olake-go/deploy/olake-deploy-helm/` | `olake-deploy-helm` | Run OLake on Kubernetes with the Helm chart |
| `olake-go/olake-troubleshoot/` | `olake-troubleshoot` | Logs, stage triage, error to fix |

`olake-go/features/` holds cross-cutting feature skills, and `olake-go/experimental/` holds skills for features
that are on `staging` and not yet released.

## Contributing

1. Copy `template/SKILL.md.tmpl` to `<plugin>/<group>/<skill-name>/SKILL.md`. The folder name must match
   `name` in the frontmatter.
2. Add the skill path to `<plugin>/.claude-plugin/plugin.json`. A new plugin also needs an entry in
   `.claude-plugin/marketplace.json`: the checks only see plugins listed there.
   In `olake-go`, drafts (`TODO` in `description`) stay out of `plugin.json`, so they do not ship; after adding a
   skill there, run `python tools/gen_matrix.py` to add it to
   `olake-go/olake-protocol/references/compatibility-matrix.md`; never edit that file by hand.
3. Run the checks:

   ```bash
   pip install -r tools/requirements.txt
   python tools/validate.py
   python tools/gen_matrix.py --check
   python tools/check_links.py
   ```

`olake-go/OLAKE_VERSION` is the one
[olake-go release](https://github.com/datazip-inc/olake-go/releases) every skill is verified against.
It ships with the plugin and is the default image tag of `run_sync.sh`. After re-checking the skills
against a new release, bump it there and run `python tools/gen_config_refs.py`; `validate.py` fails on
any olake link at another tag. No skill carries its own version.
