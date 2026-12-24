# From a log to the code

How to tell which repo and which version wrote a log line, and how to find the code from it.
`scripts/log-origin.py` does steps 1 to 3 below; read this when its output is not enough.

## Contents

- 1. Which component wrote the line
- 2. Which version
- 3. Find the code
- 4. Product bug or setup problem
- Lines that point elsewhere

## 1. Which component wrote the line

| Where the line is | Component | Repo and folder |
| --- | --- | --- |
| `logs/sync_<UTC time>/olake.log` in a task or config folder (every command writes one, not only sync) | Driver | olake, `drivers/`, `protocol/`, `destination/` |
| A line starting `Iceberg[<port>]` inside `olake.log` | Iceberg Java writer | olake, `destination/iceberg/olake-iceberg-java-writer/` |
| `logs/worker.log` in a task folder | Worker activity for that task | olake-helm, `worker/` |
| `docker compose logs temporal-worker`, `kubectl logs deploy/olake-workers` | Worker process | olake-helm, `worker/` |
| `docker compose logs olake-ui`, `kubectl logs deploy/olake-ui` | UI server and API | olake-ui, `server/` |
| A toast or message in the browser | Frontend, usually showing an API error | olake-ui, `ui/`, then `server/` for the message |
| `<CONFIG_DIR>/<stage>.log` from `run_sync.sh` | Driver, CLI run | olake |
| S3 storage mode: `logs/sync_*/connector-*` and `logs/worker/worker-*` chunks | Driver and worker | olake, olake-helm |

Where each run mode keeps these files: `references/collect-logs.md` of the `olake-troubleshoot` skill, in the `olake-go` plugin.

Task folders: on docker compose `./olake-data/<folder>/` on the host, on Kubernetes the job storage under `/data/olake-jobs/<folder>/`.
`<folder>` is the SHA-256 of the workflow ID for sync and clear-destination (`sync-<projectID>-<jobID>`), and the operation ID (`<kind>-<projectID>-<hex>`) for spec, test connection, discover and stream difference.
The UI's log download for a job (`GET /api/v1/project/<id>/jobs/<id>/logs/download`) is a `.tar.gz` of that folder's `state.json` and `logs/`.

Lines in `olake.log` and `worker.log` are JSON: `{"level", "time", "message"}`, sometimes with more fields (`image`, `command`).
A structured payload sits as a JSON object under `message`.
A Go panic is plain text, with stack frames naming the file and line.

## 2. Which version

| Component | Where the version shows | Notes |
| --- | --- | --- |
| Driver | `Ruuning OLake sync with version <v>` near the top of a sync's `olake.log` (the typo is in the code); discover logs `Running OLake sync with version <v>` | A released image prints its tag, a locally built image `dev`, a run from source `Not Available`. No commit SHA is logged |
| Driver | `worker.log`: `running container` with `"image":"olakego/source-<driver>:<tag>"`, or `Starting pod <name> with image <image>` on Kubernetes | Same tag as above |
| State | `Running sync with state: {...,"version":N}` | The state version, not the release |
| UI | Startup line of the UI server, `telemetry initialized with user ID: ..., and App version: <v>`, missing when telemetry is off | Not in task logs: `docker exec olake-ui printenv APP_VERSION`, the image tag, or `current_version` from `GET /api/v1/platform/releases` |
| Worker | Not logged | The image tag: `docker inspect <worker container> --format '{{.Config.Image}}'`, or the chart values |
| Chart | Not logged | `helm list -n <namespace>` |

A version maps to a git tag of the same name: `vX.Y.Z` in olake for drivers, in olake-ui for the UI, in olake-helm for the worker, and `olake-<chart version>` in olake-helm for the chart.
`stag-<v>` and `dev-<v>` images were built from `staging` or another branch: ask which commit, since the tag names none.
Run `git -C <repo> fetch -q --tags origin` before searching a tag.

## 3. Find the code

All three repos build errors as wrap chains, `fmt.Errorf("failed to <action>: %w", err)` or `%s`, so a logged error reads outer to inner: `failed to run sync: failed to verify publication existence: ERROR: permission denied ...`.

1. Split the message at `: `.
2. Drop the variable parts: quoted values, numbers, IDs, paths, JSON.
3. Search each remaining fragment as fixed text at the user's version:

   ```bash
   git -C <repo> grep -n -F -e '<fragment>' <tag> -- '*.go' '*.java' '*.ts' '*.tsx'
   ```

4. The innermost fragment found in OLake's code is where the failure starts.
   Fragments found in no repo come from a library or the source database (`SQLSTATE`, `ORA-`, AWS error codes): read the call site of the fragment just outside them.
5. A Go panic or Java exception has stack frames with file and line: read those at the tag first.

Telemetry-only error codes (`config.flag_missing`, a driver's `internal/errors.go`) never reach the log.
`check` always exits 0 in olake: its verdict is the `CONNECTION_STATUS` line, `"status":"FAILED"` with a `message`.

## 4. Product bug or setup problem

| Sign | Most likely |
| --- | --- |
| A `triage_logs.py` match with a config, credential, network or permission cause | Setup: give the user the fix |
| An error from the source database or cloud API (`permission denied`, `SQLSTATE`, `AccessDenied`) that matches a documented prerequisite | Setup: the driver or destination skill names the prerequisite |
| A panic, `nil pointer`, `index out of range`, a type conversion error on valid data | Product bug |
| Rows lost, duplicated or wrong in the destination with a valid config | Product bug, unless the sync mode or cursor explains it (`olake-driver-abstract`) |
| Behaviour differs from the docs or the spec for the same version | Product bug, or a doc bug |
| Works on `staging` but not on the user's tag | Already fixed: find the commit with `git log <tag>..origin/staging -- <file>` |

## Lines that point elsewhere

| Line | Means | Look at |
| --- | --- | --- |
| `Sync failed: connector exited with code 1. See Sync logs for the error.` (`worker.log`) | The driver failed; the worker only saw the exit code | The same task folder's `logs/sync_*/olake.log` |
| `Sync failed due to insufficient memory`, `Sync failed because Kubernetes evicted the sync pod`, `execution failed: pod <name> failed (exit code: 137, ...)` | Out of memory or eviction, not a code path | Memory limits and batch size; olake-helm `worker/utils/failure/failure.go` lists the headlines |
| `pod is waiting to be scheduled`, `could not be scheduled for`, `pod timed out after` | Kubernetes scheduling | Cluster capacity, node selectors, the `olake-helm-deploy` skill |
| `image pull <image>:` or `image pull for <image> timed out` | The driver image could not be pulled | Registry access, the tag, `CONTAINER_REGISTRY_BASE` |
| `no valid JSON block found in output` (worker) | The driver printed no JSON result as its last stdout line | That task's `olake.log`: the driver failed before its result |
| `connector version <v> does not support S3 storage mode` | Driver too old for the worker's storage mode | The driver version against the worker |
| `missing required environment variables: [...]` (worker start) | Worker config | olake-helm `worker/constants/config/config.go` and the chart's worker ConfigMap |
| `failed with non retryable error` (olake) | Wrapper text from `constants.ErrNonRetryable`; the cause is the wrapped error | The fragment after it |
| `error in request <path>: <err>` (UI server) | Logged by the API's error response helper | The handler for `<path>` in olake-ui `server/routes/router.go`, then `<err>` |
