# GitOps tests

How to test a change to OLake GitOps: olake-ui's reconciler, which turns manifests into sources, destinations and jobs, and the worker's failure indicators.
The test replaces steps 5 and 6 of the skill (create through the API) with manifests, then verifies as usual.
Product facts (manifest fields, status, re-sync, secret references, failure indicators) are in the `olake-ui-gitops` skill of the `olake-ui` plugin (`/plugin install olake-ui@olake-ai-skills`); without it, read `<olake-ui>/server/internal/gitops/README.md` from the code under test, never from memory.

## Contents

- When and which mode
- 1. Turn GitOps on
- 2. Manifests
- 3. Apply and wait
- 4. Checks
- 5. Cases to pick from
- 6. Teardown additions

## When and which mode

Use this reference when the change touches olake-ui `server/internal/gitops/`, the ETL, Temporal or database code it calls, the worker's `executor/*/indicator.go` or `IndicatorWorkflow`, or the chart's GitOps templates and values, or when the user asks for a GitOps test.

| Change touches | Mode |
| --- | --- |
| `reconciler/`, `secretref/` (except `k8s.go`), `file/`, or the code they call | File mode on docker compose |
| `kubernetes/`, `secretref/k8s.go`, the chart, or the worker's Kubernetes indicator | Kubernetes mode on kind |
| The user asks for both, or the change is in `reconciler/` and the user asks whether both modes work | Both, one stack each, the same cases |

The reconcile rules live in `reconciler/` and are shared, so file mode covers them; Kubernetes mode adds the watches, the annotations and the RBAC.

## 1. Turn GitOps on

**docker compose.** Merge into the existing olake-ui block of `<run-dir>/compose.override.yml` (docker-compose reference, section 1), with absolute paths: compose resolves relative paths against the folder of the first compose file, which is `<olake-ui>`, not the run directory.

```yaml
services:
  olake-ui:
    environment:
      OLAKE_GITOPS_MODE: file
      E2E_SOURCE_PASSWORD: <test source password>     # read by ${env:E2E_SOURCE_PASSWORD}, when the test uses a reference
    volumes:
      - <run-dir>/gitops:/etc/olake/gitops
```

Create `<run-dir>/gitops/` before the start, and record the existing indicators for teardown: `docker ps -a --filter label=olake.io/indicator=true --format '{{.Names}}' > <run-dir>/indicators-before.txt`.

**kind.** Add to `<run-dir>/values.yaml` (kind reference, section 3):

```yaml
gitops:
  enabled: true
olakeUI:
  replicaCount: 1
```

Check, on either: the olake-ui log shows `GitOps file watcher watching /etc/olake/gitops` (compose) or `GitOps controller manager configured for labelled ConfigMap/Secret watch in namespace olake` (kind), and no `gitops initialization failed`.

## 2. Manifests

Write one manifest per source, destination, job and stream selection, in `<run-dir>/<test-dir>/manifests/` first, then copy them into place in step 3.

- `config` of the source and destination: the same config the API path would build (skill step 5, item 3), from the spec of the version under test.
- `version`: the run tag when a driver was built; the stack runs with `CUSTOM_DRIVER_VERSION`, so the server treats it as v1.0.0 or later.
- `userId`: `1`, the admin user of the stack; `projectId`: `"123"`.
- Stream selection: discover once through the API (skill step 6), and keep the test streams of `data.selected_streams`, each with an explicit `sync_mode`.
- Names: `<NN>-<case>` prefixes per test, so tests in one stack stay apart (reuse reference); Kubernetes object names 63 characters or fewer.
- In Kubernetes mode, a streams object's `job` is the job's ConfigMap name; in file mode, the job's OLake name.

## 3. Apply and wait

Every apply carries a new reconcile request, so the wait knows the status belongs to it:

- **Compose:** set `"reconcileRequest": <n>` (1, then 2, ...) in each changed file, then copy the files into `<run-dir>/gitops/`.
  Status: `jq '."<kind>//<name>"' <run-dir>/gitops/.olake-gitops-state.json`; done when `reconcileHandled` is `<n>` and `phase` is `Ready` or `Failed`.
- **kind:** `kubectl --kubeconfig <run-dir>/kubeconfig -n olake apply -f <run-dir>/<test-dir>/manifests/`, then for each object `kubectl --kubeconfig <run-dir>/kubeconfig -n olake annotate cm <name> olake.io/reconcile-request="<n>" --overwrite`.
  Status: `kubectl --kubeconfig <run-dir>/kubeconfig -n olake get cm <name> -o jsonpath='{.metadata.annotations.olake\.io/reconcile-handled} {.metadata.annotations.olake\.io/phase} {.metadata.annotations.olake\.io/message}{"\n"}'`.

| Wait | Fails at once on | Silence limit |
| --- | --- | --- |
| Source or destination reconcile | `Failed` when the case expects `Ready`, or a `parse` line for the file in olake-ui's log | 5 minutes |
| Job reconcile (connection tests and discover) | `Failed` when the case expects `Ready` | 15 minutes |
| A dependency wait the case does not expect | `Pending` with `waiting for ...` for 2 minutes after the dependency is `Ready` | - |

Poll every 15 seconds; a manifest that is still `Pending` with `retrying:` points at Temporal or the database, not the case.

## 4. Checks

Each case passes only on evidence from all four places that apply:

1. **Status:** the phase and message of each manifest, as in step 3, and its entity id.
2. **OLake database:** one row per name, and the job's catalog in the split format.
   Find the table prefix once, then query:

   ```bash
   docker exec temporal-postgresql psql -U temporal -d postgres -tAc "select tablename from pg_tables where tablename like 'olake-%-job'"
   docker exec temporal-postgresql psql -U temporal -d postgres -tAc 'select id, name, streams_config is null, available_streams_config is not null, selected_streams_config is not null, updated_at from "<prefix>-job" where deleted_at is null'
   ```

   On kind: `kubectl --kubeconfig <run-dir>/kubeconfig -n olake exec postgresql-0 -- psql -U temporal -d postgres -tAc '<query>'`.
3. **Connector runs:** every check, discover and sync makes one workflow directory (docker-compose reference, section 3; kind reference, section 5).
   Count them before and after a step that must run nothing (an unchanged re-apply, a request on a `Ready` object, an olake-ui restart): the count stays the same, and so does the job's `updated_at`.
4. **Data:** start a sync with sync now (skill step 6, item 3), then verify with Spark as in skill step 7; only the selected tables are written.

For a failure case, also check the indicator: its name (`olake-failed-<kind>-<name>`, cut to 63 characters), its message (`docker logs <name>`, or `kubectl ... describe pod <name>` and the `SyncFailed` event), and that it is gone once the case is fixed and the manifest is `Ready`.

## 5. Cases to pick from

Pick the cases the change can affect; each line is one case.

| Area | Case and expected result |
| --- | --- |
| Create | Source, destination, job and streams applied together all become `Ready`; one row each; split catalog only, with exactly the selected streams; a sync writes only those tables. In Kubernetes mode, the destination as a Secret |
| Steady state | Re-applying unchanged content runs nothing and writes nothing; so do label or annotation changes (Kubernetes) and reformatted JSON (file) |
| Restart | Restarting olake-ui reconciles every manifest without a connector run or a row change |
| Streams edit | Runs stream difference, clears only the changed stream, and the next sync reloads it |
| Edit during a clear | A job edit while the clear runs stays `Pending` and is applied when the clear ends; never `Failed` |
| Activation | `activate: false` pauses the schedule, `true` resumes it |
| Source edit | Re-reconciles its jobs without a discover |
| Schema change | A new table and a new column in the source are picked up by the next streams edit; with `sync_new_columns: true` the column joins the selection |
| Lost status (Kubernetes) | `kubectl replace` on a streams ConfigMap drops its annotations and recovers with no clear destination |
| Ordering | A job applied before its source or its streams waits as `Pending` with no indicator, then becomes `Ready` |
| References by id | A job names its source and destination by numeric id; a streams manifest names its job by id |
| Many at once | Many sources, destinations and jobs applied together create one row each |
| Delete | Removing a job or streams manifest keeps the OLake job |
| Invalid manifest | Bad JSON, missing `projectId`, bad `userId`, unknown `type`, a job without `frequency`: each `Failed` with its reason and an indicator. In file mode, unparseable JSON has no status: the check is the `parse` log line |
| Bad credentials | A source with a wrong password is `Failed` with an indicator, its jobs wait; fixing it removes the indicator and the jobs become `Ready`. A job that failed at discover recovers when only its source is fixed |
| Outage (opt-in, disruptive) | With Temporal or the database stopped, manifests wait as `Pending` (`retrying:`) and become `Ready` when it is back |
| Secret reference | `${env:...}` (file) or `${secrets:...}` (Kubernetes) resolves, and the database holds the resolved value; a missing one is `Failed` with an indicator. In Kubernetes mode a Secret without `olake.io/managed=true` is refused, and a rotated Secret is applied on a reconcile request |
| Re-sync | A `Failed` source fixed outside GitOps stays skipped until a reconcile request, then becomes `Ready`, and the request is answered once; a request on `Ready` objects runs no connector |
| Streams v2 only | A full catalog with `streams[]` is refused and leaves the stored catalog as it was; an empty `selected_streams` is refused; a source below v1.0.0 fails its jobs (needs a stack without `CUSTOM_DRIVER_VERSION` and a released old driver) |

## 6. Teardown additions

- **Compose:** `down -v` does not remove indicator containers, which the worker starts outside the compose project.
  Remove only those not in `<run-dir>/indicators-before.txt`: `docker rm -f <name>`.
- **kind:** deleting the cluster removes everything.
