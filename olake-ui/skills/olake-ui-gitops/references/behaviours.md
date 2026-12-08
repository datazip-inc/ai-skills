# How the GitOps reconciler behaves

What a reconcile does, when it runs, and what it leaves alone.
Read from olake-ui v0.9.3 (`server/internal/gitops/reconciler/`, `kubernetes/`, `file/watcher.go`), the chart `olake-0.0.36` (`docs/gitops.md`, `templates/olake-ui/gitops-rbac.yaml`) and the worker at olake-helm v0.5.1 (`worker/executor/*/indicator.go`).

## Contents

- What one reconcile does
- When a reconcile runs
- Phases and retries
- Status
- Changes and their effects
- A clear destination that never ends
- What GitOps never does
- Edits in the UI or the API
- Failure indicators
- Security

## What one reconcile does

| Kind | Steps |
| --- | --- |
| Source, destination | Parse and check the manifest; resolve the secret references; find the entity by `name`; if it is new or differs from the manifest, test the connection, then create or update it |
| Job | Find its source, destination and streams manifest; check the source is v1.0.0 or later; on create, or when the job is switched to another source or destination, test both connections; discover the source and merge the selection with it; create or update the job; set its activation |
| Streams | Nothing on its own: the job's reconcile applies it and writes its status |

A job reconcile runs discover only on create, when it is switched to another source or destination, or when its streams manifest changed.
When the merged catalog equals the stored one, the job is not updated, so its running syncs go on.

## When a reconcile runs

- A manifest is created or its content changes.
  In Kubernetes mode, a change to labels or annotations only, or a reformat of the JSON in file mode, does not count.
- A source, destination or streams manifest changes: every job that refers to it reconciles too.
- A reconcile request (SKILL.md, Force a re-sync).
- A `Ready` source or destination with secret references, every refresh interval (references/secret-refs.md).
- olake-ui starts: every manifest is read, and those whose stored status matches their content are skipped.
- A `Pending` resource, every 30 seconds.

A `Ready` or `Failed` resource whose content did not change is skipped, so a `Failed` one stays `Failed` until its content, a dependency, or a reconcile request changes.

## Phases and retries

| Phase | Meaning | Next |
| --- | --- | --- |
| `Pending` | Waiting for a dependency (`waiting for source "<name>"`, `waiting for destination ...`, `waiting for Streams referencing job "<name>"`), for a clear destination to end, or retrying a transient error (`retrying: <error>`) | Tried again every 30 seconds. A dependency wait has no limit; a transient error turns `Failed` after 30 minutes (`sync retry timed out after 30m0s`) |
| `Ready` | The entity matches the manifest | Skipped until something changes |
| `Failed` | A manifest error, a failed connection test, a failed discover, or a refused create or update | A failure indicator starts. Retried only on a change of the manifest, of a dependency, or a reconcile request |

Transient errors are Temporal or the OLake database out of reach, and network errors of a secret provider.
A failed connection test or discover is a `Failed`, not a retry.
A job whose source or destination is not in OLake yet (for example its create failed) waits as `Pending` with no indicator; fixing the source makes the job reconcile.

## Status

| Field | Kubernetes mode | File mode |
| --- | --- | --- |
| Phase | Annotation `olake.io/phase` | `phase` in the state file |
| Reason | `olake.io/message` | `message` |
| OLake entity id | `olake.io/entity-id` | `entityId` |
| Content hash, for the skip | `olake.io/observed-hash` | `observedHash` |
| Last reconcile request answered | `olake.io/reconcile-handled` | `reconcileHandled` |
| Change log | Events `Synced` (normal), `Pending`, `SyncFailed` (warning) on the object | olake-ui log: `gitops <kind> "<name>": synced to OLake (entity <id>)`, `...: failed: <reason>`, `...: Pending: <reason>` |

The state file is `.olake-gitops-state.json` in the manifest folder, or `OLAKE_GITOPS_STATE_FILE`; its key is `<kind>//<name>`, where `<name>` is the manifest's `name`, or for streams its `job` value.
A Pending or Failed status still carries the entity id when the entity exists: it means the latest manifest is not applied, not that there is no entity.

Lost status (a `kubectl replace`, a forced sync or server-side apply that rewrites the annotations, a deleted state file) is safe: every object reconciles again and finds its entity by name.
Sources and destinations stay as they are; each job runs discover again and is updated only if the merged catalog differs.
Argo CD's default sync and plain `kubectl apply` keep the annotations.

## Changes and their effects

Each update goes through the same server code as the UI, with the same effects on running syncs (`olake-ui-manage` references/behaviours.md, in this plugin).

| Change in the manifest | Effect |
| --- | --- |
| Source or destination config, type or version | Connection test, then update: cancels the running syncs of every job that uses it. Its jobs reconcile again, with no discover and no job update; a `Failed` job retries |
| Job `frequency` or `advanced_settings` | Job update: cancels its running sync, changes the schedule |
| Job `source` or `destination` | Connection tests, discover, job update |
| Job `activate` | Pauses or resumes the schedule; a paused job refuses sync now |
| Streams selection | Discover, stream difference, job update: cancels the running sync, then clears the destination tables of the streams that differ, and their state |
| A job update while a clear destination runs | `Pending` until the clear ends, then applied |
| `name` of a source, destination or job | A new entity; the old one stays in OLake, unmanaged |

## A clear destination that never ends

A streams change starts a clear destination, and the job's next update waits as `Pending` until it ends.
The worker retries a clear whose driver fails, without a limit, and keeps the job's schedule paused all that time, so the job can stay `Pending` for good.

- Is it still running: `curl -s -K ~/olake/api/olake.curl <api>/jobs/<id>/clear-destination` shows `data.running`.
- Why it fails: the clear's `worker.log` and driver log, read as for a sync (`olake-ui-manage`, Logs of a run; its run has `job_type` `clear`).
- Stop it and resume the schedule: `curl -s -K ~/olake/api/olake.curl -X POST http://localhost:8000/internal/project/123/jobs/<job id>/clear-destination/recover`.
  `jobs/<id>/cancel` does not stop a clear.
  The tables of the changed streams may then be only partly cleared: fix the cause, and run clear destination again before the next sync.

The job's waiting update is applied at its next 30-second retry after the clear is gone.
How the worker retries a clear: `references/task-lifecycle.md` of the `olake-helm-deploy` skill, in the `olake-helm` plugin (`/plugin install olake-helm@olake-ai-skills`), Retries.

## What GitOps never does

- Delete: removing a manifest, or a Argo CD or Flux prune, keeps the OLake entity, and in file mode drops the manifest's status.
  Delete the entity in the UI or the API afterwards (`olake-ui-manage`, Change a job), job first.
- Start a sync: a new job runs on its schedule; start one with sync now (`olake-ui-manage` step 9).
- Order: there are no sync waves; a job waits as `Pending` until its source, destination and streams are applied.
- Run on more than one olake-ui: there is no leader election, so Helm refuses `olakeUI.replicaCount` above 1.

## Edits in the UI or the API

The UI does not mark or lock managed entities.
An edit made there stays until the next reconcile that compares that field:

- A source or destination: the next reconcile of it (a manifest change, a request, a secret refresh) puts the manifest's values back.
- A job's `frequency`, `advanced_settings`, source, destination and activation: the next reconcile of the job puts them back.
- A job's streams changed in the UI stay until the streams manifest changes.

Keep managed entities managed in git only.

## Failure indicators

When a resource turns `Failed`, olake-ui starts the Temporal workflow `IndicatorWorkflow`, and the worker creates `olake-failed-<kind>-<name>`, where `<name>` is the file's OLake name in file mode, or the object name in Kubernetes mode, made DNS-safe and cut to 63 characters in all.
It runs the worker's own image, so it needs no pull.
It is removed when the resource is next `Ready`.

| | docker compose | Kubernetes |
| --- | --- | --- |
| What | A container that prints the error and keeps running | A pod that writes the error to its termination log and exits 1, so it shows `Error` |
| Labels | `olake.io/indicator=true`, `olake.io/kind`, `olake.io/resource` (the full name), `olake.io/phase=Failed` | `olake.io/indicator=true`, `olake.io/kind`, `olake.io/resource` |
| List | `docker ps --filter label=olake.io/indicator=true --format '{{.Names}}'` | `kubectl -n <ns> get pods -l olake.io/indicator=true` |
| Error | `docker logs <name>` | `kubectl -n <ns> describe pod <name>`; also a `SyncFailed` warning event on the pod |

- A file that fails to parse gets no indicator (references/manifests.md, File mode).
- A Kubernetes object name over 63 characters gets no indicator: the pod's `olake.io/resource` label is refused.
- An indicator stays when its failed manifest is removed: delete it by hand (`docker rm -f <name>`, `kubectl -n <ns> delete pod <name>`).
- Alert on the `olake.io/indicator=true` label, or on `SyncFailed` events.
- Indicator pods mount no ServiceAccount token.

## Security

- Write access to the manifests is admin access to OLake: a config can point a connection test at any host, with resolved secrets.
- Kubernetes mode: the chart's GitOps Role grants get, list, watch, update and patch on every Secret and ConfigMap in the namespace, because olake-ui writes status annotations on Secret-backed sources too.
  Only olake-ui's code limits it to labelled objects; run OLake in a namespace of its own.
- File mode: `${env:...}` can read any variable of olake-ui, its own credentials included (`OLAKE_SECRET_KEY`, the database password, `OLAKE_GITOPS_SECRETS_*`).
  Keep write access to the manifest folder as narrow as access to the host.
- Cloud secret managers: scope olake-ui's identity to the secrets it needs.
