---
name: olake-ui-gitops
description: "Manage OLake sources, destinations, jobs and stream selections as code with OLake GitOps, in file mode on docker compose or ConfigMaps on Kubernetes. Use for OLake config in git, olake.io annotations, .olake-gitops-state.json, olake-failed pods, or objects not syncing. Not for installs or UI work."
metadata:
  status: experimental
---

# Manage OLake with GitOps

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

olake-ui has a reconciler built in: it reads manifests, one per source, destination, job or stream selection, and creates or updates each OLake entity to match, through the same server code as the UI.
It runs in one of two modes, set by `OLAKE_GITOPS_MODE` on olake-ui:

| Mode | Where | Manifests | Status |
| --- | --- | --- | --- |
| `file` | docker compose, or Kubernetes with a mounted folder | JSON files in a folder, `/etc/olake/gitops` in the container | `.olake-gitops-state.json` in that folder, and olake-ui's log |
| `kubernetes` | Helm, olake-ui inside the cluster | ConfigMaps and Secrets labelled `olake.io/managed: "true"`, in olake-ui's namespace | `olake.io/*` annotations on each object, and events |

Unset or empty turns GitOps off; any other value stops olake-ui at start (`unknown OLAKE_GITOPS_MODE`).
Every field of every kind, in both modes: [references/manifests.md](references/manifests.md).
Credentials in a secret manager instead of git: [references/secret-refs.md](references/secret-refs.md).
Argo CD Application settings, and a health check that shows OLake's phase: [references/argocd.md](references/argocd.md).
When a reconcile runs, what each change does to running syncs and tables, failure indicators and security: [references/behaviours.md](references/behaviours.md); read it before changing a manifest of a job that has synced.

## When to use

- Put OLake sources, destinations, jobs and stream selections in git, or move existing ones there.
- Turn GitOps on (file mode on docker compose, Kubernetes mode with the Helm chart), write the JSON manifests or the labelled ConfigMaps and Secrets, and apply them with a git checkout, kubectl, Argo CD or Flux.
- Keep credentials out of git with secret references: AWS, GCP, Azure, Kubernetes Secrets, environment variables.
- Change a managed entity, rotate its credentials, read its status, or force a re-sync.
- A manifest stays `Pending`, turns `Failed`, or has an `olake-failed-*` pod or container; the user asks about `olake.io` annotations or the `.olake-gitops-state.json` file.
- Not covered:
  - installing the stack: `olake-ui-deploy` (this plugin) for docker compose; `olake-helm-deploy` in the `olake-helm` plugin (`/plugin install olake-helm`) for Kubernetes.
  - creating items by hand in the UI or API: `olake-ui-manage` (this plugin).
  - testing OLake code changes: `olake-e2e-test`, in the `olake-dev` plugin.
  - what a driver's config keys and sync modes mean: the `olake-go` plugin (`/plugin install olake-go`); without it, the `title` and `description` of each key in the spec's JSON schema, and nothing beyond them.

## Inputs to collect

Ask one question at a time, only for what the request and the defaults below do not settle; never this table as a list.

| Input | Default |
| --- | --- |
| Mode | `file` on docker compose, `kubernetes` on Helm |
| Manifest folder (file mode) | `olake-gitops/` in the stack's folder, mounted at `/etc/olake/gitops` |
| Namespace (Kubernetes mode) | The release namespace, `olake` |
| How manifests are applied | File mode: files written into the folder, or a git checkout of it. Kubernetes mode: `kubectl apply`, or Argo CD or Flux from a repository |
| Sources, destinations, jobs and streams | Required: as for `olake-ui-manage` |
| Credentials | Secret references, never values in git: `${env:...}` in file mode, `${secrets:...}` in Kubernetes mode, or a cloud secret manager |

## Prerequisites

- [ ] olake-ui v0.9.0 or later; on Kubernetes, chart `olake-0.0.34` or later and worker v0.5.0 or later for failure indicators.
- [ ] Every source driver at v1.0.0 or later: a job on an older source fails (`GitOps requires source version v1.0.0 or later`).
- [ ] The stack runs, and its UI answers on `http://localhost:8000` (port-forwarded on Kubernetes).
- [ ] Kubernetes mode: OLake in a namespace of its own (references/behaviours.md, Security).

## Steps

1. Turn GitOps on.
   - docker compose: `olake-ui-deploy` references/settings.md, section GitOps file mode (this plugin).
   - Kubernetes: `olake-helm-deploy` references/values.md, section GitOps, in the `olake-helm` plugin.
     Without that plugin, add to the values file and upgrade with the same file:

     ```yaml
     gitops:
       enabled: true
     olakeUI:
       replicaCount: 1
     ```

   Check olake-ui's log for `GitOps file watcher watching /etc/olake/gitops` (file mode) or `GitOps controller manager configured for labelled ConfigMap/Secret watch in namespace <ns>` (Kubernetes mode).
2. Log in and read the user id for `userId`, as in `olake-ui-manage` step 1, then `curl -s -K ~/olake/api/olake.curl http://localhost:8000/api/v1/users`.
   `projectId` is always `"123"`.
3. Pick the driver versions and get each spec, as in `olake-ui-manage` steps 2 and 3; build each `config` only from keys the spec defines.
4. Get the stream selection: test the source and discover, as in `olake-ui-manage` steps 4 and 6, then keep the wanted entries of `data.selected_streams` and set `sync_mode` on each.
5. Write one manifest per source, destination, job and stream selection (references/manifests.md), with every credential as a secret reference (references/secret-refs.md).
6. Apply them all at once, in any order: a job waits as `Pending` until its source, destination and streams exist.
   - File mode: write the files into the manifest folder, or push them to the repository the folder is checked out from.
   - Kubernetes mode: `kubectl -n <ns> apply -f <dir>`, or commit them to the repository Argo CD or Flux syncs, with prune off and no sync waves (Argo CD: references/argocd.md).
7. Wait for each manifest's status, as in [Status](#status), until every one is `Ready` or one is `Failed`.
   A job takes longest: it tests both connections and runs discover.
8. Check the result in OLake: `GET <api>/sources`, `GET <api>/destinations` and `GET <api>/jobs` list each entity once, with the names from the manifests.
   GitOps starts no sync: a new job runs on its schedule, or start one with sync now (`olake-ui-manage` steps 9 and 10).

## Status

**File mode.** The state file holds one entry per manifest, keyed `<kind>//<name>` with the manifest's `name` (for a selection, `streams//<its job value>`):

```bash
jq . ~/olake/olake-gitops/.olake-gitops-state.json
docker logs --since 10m olake-ui 2>&1 | grep -E 'gitops |parse /etc/olake/gitops' | cut -c1-300
```

A manifest that has no entry and no `gitops` log line after 10 seconds failed to parse: look for its `parse /etc/olake/gitops/<file>` line.

**Kubernetes mode.**

```bash
kubectl -n <ns> get cm,secret -l olake.io/managed=true \
  -o custom-columns='KIND:.metadata.labels.olake\.io/kind,NAME:.metadata.name,PHASE:.metadata.annotations.olake\.io/phase,ID:.metadata.annotations.olake\.io/entity-id,MESSAGE:.metadata.annotations.olake\.io/message'
kubectl -n <ns> get events --field-selector reason=SyncFailed --sort-by=.lastTimestamp | tail
```

**Waiting for one change.** An old `Ready` still shows until the new reconcile writes its status.
To know that the status belongs to the latest change, send a new reconcile request with it and wait until the handled value equals it and the phase is not `Pending`:

- File mode: set a new top-level `"reconcileRequest"` in the same save as the change; wait for `reconcileHandled` in the state file.
- Kubernetes mode: after the apply, run `kubectl -n <ns> annotate cm <name> olake.io/reconcile-request="$(date +%s)" --overwrite` (`secret` for a Secret), and wait for `olake.io/reconcile-handled`.

Poll every 15 seconds.
Stop at the first `Failed`; stop and report when nothing changed for 5 minutes on a source or destination, or 15 minutes on a job.

## Change, rotate, re-sync

- **Change an entity:** edit its manifest and apply it, as in steps 6 and 7.
  A source or destination update, a job update and a streams change each cancel running syncs, and a streams change clears the tables of the changed streams: references/behaviours.md, Changes and their effects.
- **Rotate a credential:** change it in the secret manager.
  It reaches OLake at the next refresh interval (default 1 hour), or now with a re-sync.
  An `${env:...}` value needs an olake-ui restart first.
- **Force a re-sync:** for a fixed secret, a `Failed` resource whose cause was fixed outside git, or after an outage.
  Set a new reconcile request (Waiting for one change): any value that differs from the last one.
  A request on a streams manifest re-runs its job.
  The annotation can also live in git: committing a new value re-runs the object at the next sync.
- **Stop managing an entity:** remove its manifest; the OLake entity stays.
  To delete it too, delete it afterwards in the UI or the API (`olake-ui-manage`, Change a job), jobs first.
- **Rename:** never change `name`; it creates a second entity.

## Fix a failure

1. Read the reason: the phase message (Status), or the failure indicator (references/behaviours.md, Failure indicators):

   ```bash
   docker ps --filter label=olake.io/indicator=true --format '{{.Names}}' | xargs -n1 docker logs   # docker compose
   kubectl -n <ns> get pods -l olake.io/indicator=true                                               # Kubernetes
   ```

2. Fix the manifest, the secret, or the external system, using the table below.
3. A manifest fix re-runs it on its own.
   A fix outside the manifest (a secret, a network rule, a database grant) needs a re-sync.
4. The indicator goes away when the resource is `Ready` again.

## Common errors

The message of a `Failed` object starts with `non-retryable sync error: `; the table gives the part after it.

| Message | Cause | Fix |
| --- | --- | --- |
| `invalid spec.config JSON` or `validation failed` | The manifest's `config` is not valid JSON, or lacks a required field (`name`, `type`, `version`, `config`; `frequency` on a job) | Fix the manifest |
| `data.projectId is required`, `data.userId must be a positive integer` | `projectId` or `userId` missing or not a number | Step 2 |
| `source connection test failed: ...`, `destination connection test failed: ...` | The connection test did not return `SUCCEEDED` | Fix the config or the external system, then re-sync if the manifest did not change |
| `waiting for source "<name>"` (Pending) | No source with that OLake name or id: the source manifest is missing, failed, or the job uses the object name instead of the OLake `name` | Check the source's status, and the job's `source` field |
| `waiting for Streams referencing job "<name>"` (Pending) | No streams manifest whose `job` names the job: its OLake name in file mode, its ConfigMap name in Kubernetes mode, or its id. In Kubernetes mode the streams object then has no status at all, and nothing reports the wrong `job` | Add it, or fix its `job` |
| `invalid destination type has been passed []` in a destination connection test | The destination `config` is flat, without the `type` and `writer` wrapper | references/manifests.md, Destination config |
| `GitOps requires source version v1.0.0 or later` | The source driver is older | Raise the source's `version` |
| `legacy streams config (streams[]) is not supported` | The streams manifest holds a full catalog | Keep only `selected_streams` |
| `streams config has no selected_streams` | Empty selection | Select at least one stream |
| `clear-destination is in progress, cannot update job` (Pending) | A clear destination of the job runs | Nothing: the update is applied when it ends. Still `Pending` after the clear should be done: references/behaviours.md, A clear destination that never ends |
| `retrying: ...` (Pending), then `sync retry timed out after 30m0s` | Temporal or the OLake database out of reach | Fix the stack, then re-sync |
| `resolve ${...}: ...` | A secret reference failed | references/secret-refs.md, Rotation and errors |
| `parse /etc/olake/gitops/<file>: ...` in the log, no status | The file is not valid JSON, has an unknown `kind`, or lacks `name` or `job` | Fix the file |
| `Forbidden` on ConfigMaps in olake-ui's log | No GitOps Role bound to olake-ui's ServiceAccount | `olake-helm-deploy` references/values.md, GitOps |
| `gitops.enabled requires olakeUI.replicaCount: 1` from Helm | More than one olake-ui replica | Set it to 1 |
| `Failed` but no indicator | An object name over 63 characters, or the worker cannot create pods or events (`spawn indicator pod failed` in the worker log) | Shorten the name; check the worker's RBAC |

## Rules

- Never put a credential in a manifest or in git: use a secret reference.
- Never change `name` of a managed entity, and never write the `olake.io/*` status annotations.
- Never prune managed objects in Argo CD or Flux, and never use sync waves for them.
- Ask before applying a change to a source, destination, job or streams manifest of a job that has synced or is syncing: it cancels the sync, and a streams change clears tables.
- Manage an entity in one place: edits in the UI to a managed entity are overwritten (references/behaviours.md).
- After the first sync of a managed job, hand over as `olake-ui-manage` Verify says: tables, row counts on both sides, the engine and queries.
- A tool the task needs is missing (for example `kubectl`): ask once, then install it yourself. Commands: `olake-protocol` references/install.md in the `olake-go` plugin, or the tool's install page. Never leave that to the user when you can run it.
- A skill the task needs is missing (for example `olake-helm-deploy` when no stack runs on Kubernetes): the user installs its plugin with `/plugin install <plugin>`. Tell them once; never install or download a skill yourself.
