---
name: olake-ui-manage
description: "Create and test OLake UI sources and destinations, discover streams, create and run jobs, follow their status and logs, and change or delete them, in the web UI or REST API. Use to connect a database, run a replication job, script OLake UI, or debug a failed test, discover or sync. Not for installs."
metadata:
  status: experimental
---

# Use OLake UI: sources, destinations, jobs and syncs

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

`${CLAUDE_SKILL_DIR}` in this skill and its references is this skill's folder; outside Claude Code, use the folder this SKILL.md is in.

The stack must already be running and reachable: `olake-ui-deploy` (this plugin) sets it up with docker compose; on Kubernetes, `olake-helm-deploy` in the `olake-helm` plugin (`/plugin install olake-helm`) installs it and port-forwards the UI to `localhost:8000`.
Every call, body and server rule is in [references/api.md](references/api.md).
What each change does to running syncs, sync state, the schedule and the destination tables is in [references/behaviours.md](references/behaviours.md): read it before changing or deleting anything that has synced.
How a task flows from the API to the driver, and where its files land: `references/architecture.md` of the `olake-ui-deploy` skill (this plugin); without that skill, [references/api.md](references/api.md) has what this skill needs: the job folder is named after the SHA-256 of the workflow ID.

## When to use

- Create, test, change or delete a source or a destination.
- Discover streams, create a job, choose streams and sync modes, run a sync, follow its status and read its run logs.
- Change, pause, cancel, clear or delete a job, in the web UI or through the REST API, or script OLake UI through its API.
- A test connection, discover or sync fails in OLake UI.
- Not covered: installing or upgrading the stack (`olake-ui-deploy`, this plugin), Kubernetes deployment (`olake-helm-deploy`, plugin `olake-helm`), GitOps manifests (`olake-ui-gitops`, this plugin), and testing OLake code changes (`olake-e2e-test`, plugin `olake-dev`).
- Also not covered: what a source's or destination's config keys mean, which sync mode to pick, and driver or writer errors.
  Those are in the `olake-go` plugin (`/plugin install olake-go`): `olake-driver-postgres` and the other `olake-driver-*` skills, `olake-destination-iceberg`, and `olake-troubleshoot` for a failing sync.
  Without that plugin, use the `title` and `description` of each key in the spec's JSON schema (step 3), and do not guess a key's meaning beyond them.

## Inputs to collect

Ask only for what is missing, one question at a time, never this table as a list, and never echo a password or key back.
Passwords and keys: offer the user to type them into the UI form themselves (Create Source or Create Destination), so they never enter the chat, or to paste them here, where they stay in the chat history.

| Input | Default |
| --- | --- |
| UI or API | The API when the agent does the work; the UI when the user wants to click through it |
| OLake URL and login | `http://localhost:8000`, `admin` / `password` |
| Source type and connection | Required |
| Destination type and its catalog and storage | Required |
| Streams and sync mode for each | Every discovered stream, with the mode the user names |
| Schedule | On demand only (`0 0 1 1 *`, started with sync now) |
| Driver versions | The newest the stack lists (step 2) |
| Work folder for request and result files | `~/olake/api` |

## In the UI

| Task | Where |
| --- | --- |
| Create or test a source | Sources, then Create Source (`/sources/new`) |
| Create or test a destination | Destinations, then Create Destination (`/destinations/new`) |
| Create a job, choose streams and sync modes | Jobs, then Create Job (`/jobs/new`) |
| Sync now, pause, edit, clear destination, delete | The job's menu in Jobs; settings at `/jobs/<id>/settings` |
| Runs and their logs | `/jobs/<id>/history`, then a run's logs |

The UI calls the same API, so the rules and errors in [references/api.md](references/api.md) apply to both.

## Steps, through the API

1. Make the work folder private, since request bodies hold credentials, write the curl config every call uses, and log in:

   ```bash
   mkdir -p ~/olake/api && chmod 700 ~/olake/api && cd ~/olake/api
   printf '%s\n' 'header = "X-OLAKE-AI-AGENT-NAME: <agent>"' 'header = "Content-Type: application/json"' \
     "cookie = \"$PWD/cookies.txt\"" "cookie-jar = \"$PWD/cookies.txt\"" > olake.curl
   curl -s -K ~/olake/api/olake.curl -d '{"username":"admin","password":"password"}' http://localhost:8000/login
   ```

   `olake.curl` holds the session cookie, the JSON content type and the `X-OLAKE-AI-AGENT-NAME` header, which marks the calls as made by an AI agent in OLake's usage stats; `scripts/api-op.py` reads it too. Write your own short name in lower case for `<agent>` (`claude-code`, `codex`, `cursor`): OLake reports it as `ai_agent_name`.
   `<api>` below is `http://localhost:8000/api/v1/project/123`; pass `-K ~/olake/api/olake.curl` on every `curl`, and add no headers of your own.
   Start every command with `cd ~/olake/api &&`: the shell may not stay in that folder between commands, and the request and result files belong in it.
2. Pick the driver versions: `curl -s -K ~/olake/api/olake.curl '<api>/sources/versions?type=<source-type>'`, and the same under `destinations`.
   The list is newest first; use the newest unless the user names one.
3. Get each spec, and build each config from its schema:

   ```bash
   python3 -I ${CLAUDE_SKILL_DIR}/scripts/api-op.py ~/olake/api sources/spec spec-src-body.json spec-src.json
   ```

   with `spec-src-body.json` holding `{"type": "<source-type>", "version": "<version>"}`.
   Read `data.spec.jsonschema` in the result, and use only keys it defines.
   An Iceberg destination keeps each catalog's keys under `properties.writer.dependencies.catalog_type.oneOf`.
4. Test the source, then the destination, with the same script (`sources/test`, `destinations/test`); the bodies are in [references/api.md](references/api.md).
   A test passed only when `data.connection_result.status` is `SUCCEEDED`; otherwise `data.connection_result.message` says why.
   For a CDC source, also read `data.connection_result.prerequisites`: a `required` check that did not pass stops CDC.
5. Create the source and the destination (`POST <api>/sources`, `POST <api>/destinations`), then list them to read their ids.
6. Discover (`sources/streams`) with `job_id` `-1` and the job's name as `job_name`.
   Check that every stream the user wants is in `data.available_streams`.
7. Build `selected_streams` from the discover result: keep the streams to sync, and set `sync_mode` on each explicitly (the discover default can differ from what the user wants).
   Drivers from v1.0.0 return the split format (`available_streams`, `selected_streams`); use it. Only an older driver returns `streams_config` (behaviours: streams catalog formats).
8. Create the job (`POST <api>/jobs`) with the source and destination ids and both streams catalogs as JSON strings, then list the jobs to read its id.
9. Note the `file_path` values `GET <api>/jobs/<id>/tasks` already lists. If a sync is still `Running`, follow it instead of starting another.
   Otherwise start a sync: `curl -s -K ~/olake/api/olake.curl -X POST <api>/jobs/<id>/sync`.
10. Follow it: poll the tasks every 15 seconds until a run with a new `file_path` appears, then read only that run.
    Stop at its first status other than `Running`, or when its logs (next section) show no new line for 2 minutes, and report which.

## Verify

- Both tests returned `SUCCEEDED`.
- The run's status is `Completed`.
- `stats.json` in the run's folder shows the synced rows; on compose it is `olake-data/<sha256 of the run's file_path>/stats.json` in the stack's folder.
- The rows are in the destination. Hand over to the user: the tables (`<namespace>.<table>`; the UI names the namespace after the job, `<job name>_<database>_<schema>`, so job `pg_shop` puts Postgres `shop.public` in `pg_shop_shop_public`, and discover's `destination_database` shows it), row counts on the source and the destination, and how to look at them: the engine for their catalog and three queries (list tables, count live rows, count by `_op_type`).
  Engines and queries: `references/query-engines.md` of `olake-destination-iceberg`, or the Verify section of `olake-destination-parquet`, in the `olake-go` plugin.

## Logs of a run

What the worker's lines and failure messages mean: `references/task-lifecycle.md` of the `olake-helm-deploy` skill, in the `olake-helm` plugin (`/plugin install olake-helm`): the steps of a task, its time limits and retries, and the worker's failure messages; the same worker runs on docker compose.

```bash
curl -s -K ~/olake/api/olake.curl -d '{"file_path":"<file_path of the run>"}' \
  '<api>/jobs/<id>/tasks/1/logs?source=all&limit=200' > logs.json
```

`source=sync` gives the driver's log, `source=worker` the worker's, `all` both by time.
With no cursor the call returns the newest lines; pass `cursor=<older_cursor>` from the response to page back.
For the whole log, download it: `GET <api>/jobs/<id>/logs/download?file_path=<file_path>`.
Look first for lines with `error` or `fatal`, then name the failing stage: test connection, discover, or sync.
For a test or a discover, the failure is in the operation's `data.error` and in its job folder (`<operation_id>/logs/worker.log`).

## Change a job

Each change below can cancel a running sync or clear tables: [references/behaviours.md](references/behaviours.md) says which.

| Task | Call | Note |
| --- | --- | --- |
| Change streams, schedule or settings | `PUT <api>/jobs/<id>` with the full create body | Cancels a running sync first. To clear the tables of streams whose settings changed, first run `jobs/<id>/stream-difference` with the new catalogs, and send its `data.difference_streams` as `difference_streams` (a JSON string) in the `PUT` |
| Pause or resume the schedule | `POST <api>/jobs/<id>/activate` | A paused job also refuses sync now |
| Cancel the running sync | `GET <api>/jobs/<id>/cancel` | |
| Clear destination | `POST <api>/jobs/<id>/clear-destination` | Drops the job's tables and resets its state; the next sync starts from a full load |
| Delete | `DELETE <api>/jobs/<id>` | Delete the jobs before their source or destination |

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| HTTP `401` | The session ended, or the stack was recreated | Log in again |
| Created items do not show in the UI | They were made under a project id other than `123` | Use `123` |
| `job is paused, please unpause to run sync` | The job is inactive | Resume it, or keep it active with a rarely firing cron |
| `a sync is already running` | A sync or a clear destination of the job is still running | Do not retry: follow that run. After a clear destination, start the sync again |
| `a sync is starting, try again` | Another agent sync is starting | Retry after 2 seconds, 3 times at most. If it stays, pause the job, then resume it |
| `the job's schedule is paused, try again later` | A clear destination is about to run | Retry after 10 seconds. Do not pause and resume the job: the clear destination needs its pause |
| `source version <v> does not support the split streams format` | The source driver is older than v1.0.0 | Send `streams_config` from discover instead, or use a newer driver |
| `... is not unique` | The name is taken in the project | Pick another name, or reuse the existing one by its id |
| `cannot delete source ... used in <n> jobs` | Jobs still use it | Delete those jobs first |

## Rules

- Run `scripts/api-op.py` yourself; never tell the user to run it. A user who calls the API by hand gets the plain `curl` call, with the `X-OLAKE-AI-AGENT-NAME` header.
- Set `sync_mode` on every selected stream; never rely on the default.
- Keep request bodies, which hold credentials, in the private work folder, and never print them.
- Ask before clear destination, deleting a job, or changing streams of a job that has synced: each drops synced data or state.
- Ask before updating a source or destination while a job that uses it is syncing: the update cancels that sync.
- A tool the task needs is missing (for example Docker): ask once, then install it yourself. Commands: `olake-protocol` references/install.md in the `olake-go` plugin, or the tool's install page. Never leave that to the user when you can run it.
- A skill the task needs is missing (for example `olake-destination-iceberg` for the queries): the user installs its plugin with `/plugin install <plugin>`. Tell them once; never install or download a skill yourself.
