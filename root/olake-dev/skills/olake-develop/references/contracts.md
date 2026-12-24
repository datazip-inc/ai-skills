# Contracts between the repos

olake, olake-ui and olake-helm share no Go module: each side keeps its own copy of names, structs, file layouts and version numbers.
A change to any row below changes every side listed, in the same piece of work, and is tested with all changed sides built together (`olake-e2e-test`).
Older releases stay in use: keep accepting the old form, or gate the new one on the driver version.
A path that is not found has moved: find it by its symbol or file name, as `change-types.md` says.

## Contents

- The contracts
- Easy to miss
- Before changing a contract

## The contracts

Paths are relative to each repo's root, read at `origin/staging`.

| Contract | olake | olake-ui | olake-helm |
| --- | --- | --- | --- |
| Driver image `[registry/]olakego/source-<driver>:<tag>`, entrypoint `./olake` | `Dockerfile` (copies the driver and both destination `spec.json` files), `.github/workflows/release-approval.yml` | `server/internal/utils/docker_utils.go` (`defaultImages`, tag filter `isValidTag`, `CUSTOM_DRIVER_VERSION` in development) | `worker/utils/utils.go` `GetDockerImageName`, `CONTAINER_REGISTRY_BASE` |
| CLI commands and flags | `protocol/root.go`, `protocol/*.go` | `server/internal/constants/constants.go` (flag consts), `server/internal/services/temporal/execute.go` (args builders) | `worker/constants/constants.go` (flag consts), `worker/utils/utils.go` `RevertUpdatesInSchedule`, `worker/utils/legacy.go` |
| Files in the task folder, mounted at `/mnt/config` (`source.json` or `config.json`, `destination.json`, `state.json`, `streams.json`, `available_streams.json`, `selected_streams.json`, `stats.json`, `user_id.txt`, `telemetry.json`, `output.json`) | `protocol/root.go`, `utils/logger/logger.go` (`stats.json`), `utils/telemetry/telemetry.go` | `server/internal/constants/constants.go`, `server/internal/services/temporal/execute.go` | `worker/constants/constants.go` (`ContainerMountDir`, file names, `OutputFileName`) |
| Command result: the last JSON line on stdout; `CONNECTION_STATUS`, `SPEC`, `CATALOG` message types; `check` exits 0 and reports its verdict in `connectionStatus` | `types/message_type.go`, `types/catalog.go`, `protocol/check.go`, `protocol/spec.go` | `server/internal/services/temporal/execute.go` reads `connectionStatus.status`, `message`, `prerequisites` | `worker/utils/utils.go` `ExtractJSONAndMarshal` (last JSON line, unwraps the log `message`, skips DEBUG lines) |
| Exit codes: non-zero is a failure, 137 is out of memory | `utils/logger/logger.go` (`Fatal` exits 1) | - | `worker/executor/docker/container.go`, `worker/utils/failure/failure.go` |
| Spec and UI schema output of `spec` | `drivers/<d>/resources/spec.json`, `destination/<x>/resources/spec.json`, `utils/spec/uischema.go` | Rendered by `ui/`; a frozen Iceberg copy in `server/internal/services/optimization/resources/spec.json` | - |
| Version gates on the driver tag | - | `server/internal/constants/constants.go` (`Default*Version`, `MinStreamsV2Version`), `server/internal/utils/version.go` (`Supports*`), frontend `MIN_*_VERSION` in `ui/src/modules/ingestion/common/constants/constants.ts` | `worker/utils/utils.go` `MinS3StorageModeVersion`, `worker/utils/telemetry/` minimum CLI version |
| Log format `{"level","time","message"}` and `logs/sync_<time>/olake.log` | `utils/logger/logger.go` | `server/internal/constants/constants.go` (`SyncLogFileName`, `WorkerLogRelDir`), `server/internal/utils/log_utils.go`, `task_logs.go`, `log_filesystem_reader.go`, `server/internal/storage/` | `worker/constants/constants.go` (`ConnectorLogDirPrefix`, `WorkerLogRelDir`), `worker/utils/failure/failure.go` (matches ` FATAL `, ` ERROR `, `panic:`, out-of-memory text) |
| Temporal: workflows `RunSyncWorkflow`, `ExecuteWorkflow`, `IndicatorWorkflow`; payloads `ExecutionRequest`, `IndicatorRequest`; task queue `OLAKE_DOCKER_TASK_QUEUE` (or `TEMPORAL_TASK_QUEUE` with an external Temporal) | - | `server/internal/services/temporal/execute.go`, `indicator.go`, `client.go` | `worker/types/executor.go`, `worker/types/types.go`, `worker/temporal/worker.go`, `workflow.go`, `worker/utils/utils.go` `GetTemporalTaskQueue`; the old integer payload of `RunSyncWorkflow` is still accepted (`worker/utils/legacy.go`) |
| Workflow IDs and task folders: `sync-<project>-<job>`, operation IDs `<kind>-<project>-<hex>`; folder = SHA-256 of the ID for sync and clear-destination, the ID itself otherwise | - | `server/internal/services/temporal/client.go`, `operation.go`, `filesystem.go`, `server/internal/utils/log_filesystem_reader.go` (a copy of the hash) | `worker/utils/utils.go` `GetWorkflowDirectory` |
| Database tables `olake-<RUN_MODE>-<entity>` and their columns | - | Owner: `server/internal/models/db.go` (GORM AutoMigrate), `server/internal/constants/` | Reads and writes directly: `worker/database/database.go`, `worker/database/job.go` (state update, `*_streams_config` columns) |
| Stored config encryption with `OLAKE_SECRET_KEY` (key hash or KMS ARN) | - | `server/internal/utils/encryption.go` | `worker/utils/encryption.go` |
| Worker callbacks to the UI server | - | `server/routes/router.go` (`/internal/worker/callback/...`), `handlers/etl/job.go` `UpdateSyncTelemetry` | `OLAKE_CALLBACK_URL` (`worker/constants/config/config.go`, chart `templates/olake-worker/configmap.yaml`), `worker/utils/telemetry/` |
| Env passed to driver containers (`TELEMETRY_DISABLED`, `IS_AI_AGENT`, `OLAKE_STORAGE_MODE`, `OLAKE_S3_*`, `OLAKE_INDEX_DB_*`, `OLAKE_WORKFLOW_ID`, `OLAKE_SECRET_KEY`) | Read in `constants/constants.go`, `utils/telemetry/`, `destination/` | Sets the worker's env in `docker-compose-v1.yml` | Docker: all worker env except `ignoredWorkerEnv` (`worker/utils/utils.go`); Kubernetes: set in `worker/executor/kubernetes/pod.go`, plus chart `global.env` |
| UI links to olake-docs: `olake.io/docs/connectors/<driver>`, writer pages, and heading anchors per UI schema section | Section ids in `utils/spec/uischema.go` | `ui/src/modules/ingestion/common/utils/utils.ts`, `SOURCE_SECTION_DOC_ANCHORS`, `getConnectorDocumentationPath` in `CreateDestination.tsx` | - |
| Images and env of the UI and worker services | - | `docker-compose-v1.yml`, `docker-compose.yml` (legacy) | `helm/olake/values.yaml`, `helm/olake/templates/` |

## Easy to miss

- **Scheduled syncs are rebuilt in the worker.** A sync flag added only in olake-ui is dropped when the worker rebuilds the args (`RevertUpdatesInSchedule`, the legacy path).
- **Secrets leak to drivers in Docker mode.** Every worker env var reaches driver containers unless it is in `ignoredWorkerEnv`.
- **Version gates live in three places:** olake-ui server consts, olake-ui frontend `MIN_*_VERSION`, and the worker.
  `CUSTOM_DRIVER_VERSION` skips the server gates in development, so a stack with a locally built driver does not test them.
- **olake-ui copies the Iceberg config** (`catalog_config.go`, the optimization mapper, a frozen `spec.json`).
- **Log text is parsed downstream:** the worker's failure classifier and result parser, olake-ui's log parser and log page.
- **The task folder hash is computed on both sides.**
- **olake-docs headings are linked from the UI:** renaming a UI schema section or a docs heading breaks the docs panel.
- **Five driver lists in olake-ui** need a new driver; olake-helm needs none.

## Before changing a contract

1. `git grep -n -F '<name>' origin/staging` in all three repos, tests included (`tests/` in olake, `server/tests/` and `ui/tests/` in olake-ui, `worker/tests/` in olake-helm).
2. Decide what an older peer does with the new form: an older driver with a newer UI and worker, and a newer driver with an older UI and worker.
3. Record the merge order in the work order's PR plan: usually the reader of a new field merges before the writer.
4. CI tests one repo against published images of the others (olake-ui's integration test uses `olakego/ui-worker:latest`; olake-helm's clones olake-ui's default branch), so a change that needs both sides is tested end to end with `olake-e2e-test`, and both PRs say so.
