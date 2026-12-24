---
name: olake-ui-deploy
description: "Install, configure, upgrade and remove the OLake UI stack (web UI and API, Temporal, worker) on one machine with docker compose, and read its logs. Use for OLake UI on a laptop, server or VM, or when its stack does not come up. Not for Kubernetes, sources, destinations or jobs, or code-change tests."
metadata:
  verified: "2026-11-23: install, settings (usage stats, data folder, host port), upgrade with data kept, tear down"
  status: experimental
---

# Run OLake UI with docker compose

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

`${CLAUDE_SKILL_DIR}` in this skill and its references is this skill's folder; outside Claude Code, use the folder this SKILL.md is in.

The stack is olake-ui's `docker-compose-v1.yml`:

| Service | Container | Port | Role |
| --- | --- | --- | --- |
| `olake-ui` | `olake-ui` | 8000 | Web UI and REST API on one port |
| `temporal-worker` | `olake-temporal-worker` | - | Runs each task (spec, test connection, discover, sync) as a driver container on the host's Docker |
| `temporal` | `temporal` | - | Workflow engine |
| `postgresql` | `temporal-postgresql` | - | Temporal's database and the OLake database (users, sources, destinations, jobs), in the volume `<project>_temporal-postgresql-data` |
| `temporal-schema-migrate`, `temporal-create-namespace`, `signup-init` | same names | - | One-shots at start; `signup-init` creates the admin user |
| `temporal-ui` | `temporal-ui` | 8081 | Only with `--profile debug` |

For each task, olake-ui writes the configs to a job folder in `olake-data/` and starts a Temporal workflow; the worker runs the driver container on that folder, and the driver writes its state, stats and logs back into it.
The flow, where each kind of state lives, and why some settings go on both services: [references/architecture.md](references/architecture.md).
The `fusion` profile (table maintenance) is not covered here.

## When to use

- Install, start, configure, upgrade or remove OLake UI with docker compose, on a laptop, server or VM.
- Install at a pinned version, log in, upgrade, read the logs and tear the stack down.
- Change its settings: admin user, data folder, encryption key, S3 log storage, custom CA and client keys for drivers, private registry, usage stats, GitOps file mode.
- The stack does not come up, or the login fails.
- Not covered: sources, destinations and jobs: `olake-ui-manage` (this plugin); GitOps manifests: `olake-ui-gitops` (this plugin); a code change under test: `olake-e2e-test` (plugin `olake-dev`); Kubernetes: `olake-helm-deploy`, in the `olake-helm` plugin (`/plugin install olake-helm`).

## Inputs to collect

Ask one question, not a list: "Install with these defaults?", showing the defaults below. Change only what the user names.

| Input | Default |
| --- | --- |
| Folder for the stack | `~/olake`. Its name is the compose project name, so every command runs from it |
| Version | The newest release of olake-ui and of the worker (olake-helm), found in step 1 |
| Settings | None. Each one the user wants: [references/settings.md](references/settings.md) |

## Prerequisites

- [ ] `docker compose version` shows v2, and Docker has about 0.5 GB free for the stack, plus room for each running driver container.
  No Docker, or `docker info` fails: install or start it yourself after one question (Rules).
- [ ] Port 8000 is free: `lsof -nP -iTCP:8000 -sTCP:LISTEN` prints nothing.
  On macOS Docker starts even when another process holds `127.0.0.1:8000`, and `localhost:8000` then reaches that process, not OLake.
- [ ] No container holds a name from the table above: `docker ps -a --format '{{.Names}}' | grep -E '^(olake-|temporal)'` prints nothing.
  The names are fixed, so one docker host runs one OLake UI stack. Ask before removing a container the user owns.

## Steps

1. Find the newest release of each image:

   ```bash
   for repo in olake-ui olake-helm; do
     git ls-remote --tags --refs "https://github.com/datazip-inc/$repo" 'v*' | sed 's#.*refs/tags/##' \
       | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1
   done
   ```

   The first line is `<ui-tag>` (image `olakego/ui`), the second `<worker-tag>` (image `olakego/ui-worker`).
2. Get the compose file of that release, in the stack's folder:

   ```bash
   mkdir -p ~/olake && cd ~/olake
   curl -fsSL https://raw.githubusercontent.com/datazip-inc/olake-ui/<ui-tag>/docker-compose-v1.yml -o docker-compose-v1.yml
   ```

3. Pin the images in `compose.override.yml`, next to it; the compose file itself names `latest`, pulled again on every start:

   ```yaml
   services:
     olake-ui:
       image: ${CONTAINER_REGISTRY_BASE:-docker.io}/olakego/ui:<ui-tag>
     temporal-worker:
       image: ${CONTAINER_REGISTRY_BASE:-docker.io}/olakego/ui-worker:<worker-tag>
   ```

   Every setting goes in this file too ([references/settings.md](references/settings.md)), so an upgrade never loses it.
   Then choose the components in `.env` in the same folder, which every later compose command reads:
   `printf 'COMPOSE_PROFILES=ingestion\n' > .env`. From v0.10.0 the compose file also holds Fusion (Iceberg
   compaction, with a Kind cluster and Spark): without a profile it starts both. Fusion too, when the user
   asks for it: `COMPOSE_PROFILES=ingestion,fusion`.
4. Start, then wait with the gate:

   ```bash
   docker compose -f docker-compose-v1.yml -f compose.override.yml up -d
   ${CLAUDE_SKILL_DIR}/scripts/compose-gate.sh <project> ~/olake
   ```

   `<project>` is the folder name (`olake`).
   The gate polls every 10 seconds and stops at the first broken state; it ends with `GATE PASS` or `GATE FAIL: <reason>`.
   With another admin login or host port, the gate needs them too: [references/settings.md](references/settings.md), Admin user and Another host port.
5. Open `http://localhost:8000` and log in with `admin` / `password`, or the admin user set in the settings.

## Verify

- The gate printed `login=200` and `GATE PASS`.
- Its `image` lines show `<ui-tag>` and `<worker-tag>`.
- Hand over: the UI at http://localhost:8000, login `admin` / `password` (tell the user to change it), the stack's folder, and the next step: sources, destinations and jobs with `olake-ui-manage`.

## Upgrade

1. Find the new tags (step 1), download the new release's compose file over the old one (step 2), and set the new tags in `compose.override.yml`.
2. Run step 4 again: compose recreates the changed services and keeps the volume and `olake-data/`.

Never move to an older release: the OLake database may hold migrations the older server does not know.

## Logs

Why a task failed, hangs or waits: `references/task-lifecycle.md` of the `olake-helm-deploy` skill, in the `olake-helm` plugin (`/plugin install olake-helm`): the steps of a task, its time limits and retries, and the worker's failure messages; the same worker runs on docker compose.

| What | Command |
| --- | --- |
| UI and API | `docker logs --since 10m olake-ui 2>&1 \| grep -i -E 'error\|fail' \| cut -c1-250` |
| Worker start-up and Temporal connection | `docker logs --since 10m olake-temporal-worker 2>&1 \| grep -i -E 'error\|fail' \| cut -c1-250` |
| Which driver image each task ran | `docker logs olake-temporal-worker 2>&1 \| grep 'running container' \| cut -c1-250` |
| One task's files | `olake-data/<workflow-dir>/`: `logs/worker.log`, and for a sync `logs/sync_<time>/olake.log`, `state.json`, `stats.json` |

The worker removes each driver container when its task ends, so its files in `olake-data/` are the record.

## Tear down

```bash
docker compose -f docker-compose-v1.yml -f compose.override.yml down      # stops the stack, keeps all data
docker compose -f docker-compose-v1.yml -f compose.override.yml down -v   # also deletes the OLake database
```

`down -v` deletes every user, source, destination and job; ask first.
`olake-data/` stays until the user deletes it.

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| `Conflict. The container name "/olake-ui" is already in use` | Another OLake UI stack, or a stopped one, holds the fixed names | Find its folder (`docker inspect olake-ui --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}'`) and run `down` there, after the user agrees |
| `localhost:8000` answers, but with another OLake or another app | Another process holds port 8000, for example a `kubectl port-forward`; Docker on macOS binds beside it | Stop it, or map another host port (settings) |
| `signup-init` exited 1 with `HTTP 409` and `Username already exists`, after a restart | `signup-init` runs on every start; the admin user already exists | Nothing to fix; the gate accepts it |
| The UI shows no sources or jobs after an upgrade | The stack started from another folder, so it made a new, empty volume | Start it from the original folder |

## Next

- Create sources, destinations and jobs: `olake-ui-manage`.
- Manage them from git: `olake-ui-gitops`.
- Run on Kubernetes instead: `olake-helm-deploy` (plugin `olake-helm`).

## Rules

- Run `scripts/compose-gate.sh` yourself; never tell the user to run it. A user who checks by hand gets the `docker compose ps` and `docker compose logs` commands.
- Run every command from the stack's folder.
- Keep settings in `compose.override.yml`, never in the downloaded compose file.
- Set the encryption key before the first source is created, and never change it afterwards (settings).
- Leave telemetry (OLake's usage stats) on, for a test stack too: OLake is open source, and these stats show its team which sources, versions and errors need work. Only the user turns it off; when they ask: [references/settings.md](references/settings.md), Usage stats.
- Ask before `down -v`, and before stopping or removing a container this stack did not create.
- A tool the task needs is missing (for example Docker): ask once, then install it yourself. Commands: `olake-protocol` references/install.md in the `olake-go` plugin, or the tool's install page. Never leave that to the user when you can run it.
- A skill the task needs is missing (for example `olake-helm-deploy`): the user installs its plugin with `/plugin install <plugin>`. Tell them once; never install or download a skill yourself.
