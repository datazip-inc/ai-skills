# Change types: what each change must touch

For each kind of change, every repo and file it must touch.
Read the rows that match the request, list each file in the work order's impact map, then confirm each one exists and matters with `git grep` on `origin/staging` (code repos) or `origin/master` (olake-docs, ai-skills).
A row that names "none" for a repo is still checked: write "not affected" with the reason.
A path that is not found has moved in a refactor: search the symbol the row names (`git grep -n '<symbol>' origin/<base>`), or the file name (`git ls-tree -r --name-only origin/<base> | grep <name>`), use where it is now, and note the stale row under Decisions in the work order.

Repos: olake (`datazip-inc/olake-go`), olake-ui, olake-helm, olake-docs, ai-skills.
`<d>` is a driver (postgres, mysql, mongodb, mssql, oracle, db2, kafka, s3); paths are relative to each repo's root.
Doc pages and pictures per driver and topic: [docs-map.md](docs-map.md).
What crosses repos and how: [contracts.md](contracts.md).

## Contents

- 1. Source config field
- 2. Destination config field
- 3. CLI flag or command
- 4. Change to what is read, typed or written
- 5. New driver
- 6. Stream option
- 7. UI API endpoint or model
- 8. UI-only change
- 9. Temporal workflow, activity or payload
- 10. Worker env var or Helm value
- 11. Log line or error message
- 12. Telemetry, encryption, GitOps
- Every change

## 1. Source config field

New or changed field in a source's `source.json`.

| Repo | Files and symbols |
| --- | --- |
| olake | `drivers/<d>/internal/config.go` (struct field and json tag, `Validate`), `drivers/<d>/internal/config_test.go` (`TestConfig*` table case), `drivers/<d>/resources/spec.json` (`title`, `description`, `default`, `required`), `utils/spec/uischema.go` (`<D>UISchema`: `ui:sections`, `ui:grid`, widget), `drivers/<d>/README.md`, `tests/<d>/testdata/source.template.json`; a helper in `utils/` when several drivers share the field (as `utils/ssl.go`). A new field's default keeps today's behaviour. A field that changes what is read or written is also row 4 |
| olake-ui | Usually none: the form renders from the spec at run time. A rule the spec cannot express (for example, the field cannot change after the source is created) goes in `server/internal/services/etl/source.go` and `ui/src/modules/ingestion/features/sources/pages/SourceEdit.tsx` with `features/sources/utils/utils.ts`; a file the driver reads from disk needs a volume in `docker-compose-v1.yml`. Check: section ids in the UI schema must stay `cdc`, `connection`, `additional` (`SOURCE_SECTION_DOC_ANCHORS` in `ui/src/modules/ingestion/common/constants/constants.ts` links them to olake-docs headings); CDC toggle fields (`ui/src/common/components/form/cdc.ts`); Playwright fixtures `ui/tests/utils/source-connector-configs.ts`; a version gate when older drivers must not get the field (row 3) |
| olake-helm | None, unless the field needs a file or secret mounted into the driver container (as for SSL certificate paths: `values.yaml`, worker executor mounts) |
| olake-docs | The driver's `index.mdx` field table (label = spec `title`), its `shared/config/<D>SourceConfig.mdx` JSON, `install/docker-cli.mdx` when the CLI config changes, the form picture `sources/<d>/*-config.webp` |
| ai-skills | `olake-go` driver skill's `references/config.md` (regenerate with `tools/gen_config_refs.py`), the driver skill text when the field changes setup |

Past examples: SSL certificate file path, across olake `cf9771b4`, olake-ui `eddbd26a`, olake-helm `2a66256`, olake-docs `4463e8f4`; Postgres `preserve_toast_values`, olake `e84166d2`, olake-ui `aa6eb234`, olake-docs `747e9c4e`.

## 2. Destination config field

| Repo | Files and symbols |
| --- | --- |
| olake | `destination/<iceberg or parquet>/config.go`, `destination/<x>/resources/spec.json`, `utils/spec/uischema.go` (`IcebergUISchema`, `ParquetUISchema`), for Iceberg `destination/iceberg/java_client.go` (properties passed to Java) and the Java writer, `destination/<x>/README.md`, `destination/destinationtest/` |
| olake-ui | Iceberg only: olake-ui keeps its own copy for Fusion: `server/internal/models/catalog_config.go`, `server/internal/services/optimization/mapper.go`, the frozen spec `server/internal/services/optimization/resources/spec.json` (`CatalogSpecVersion`); the docs link built in `CreateDestination.tsx` and `DestinationEdit.tsx` (`getConnectorDocumentationPath`) when a catalog or auth type is added |
| olake-helm | None |
| olake-docs | `writers/iceberg/catalog/<catalog>.mdx` and its `<Catalog>IcebergWriter{UI,CLI}ConfigDetails` files, or `writers/parquet/config.mdx`; the form picture |
| ai-skills | `olake-destination-iceberg` or `olake-destination-parquet` `references/config.md` and catalog files |

Past example: Azure Blob for Parquet, olake `445bb5f5`, olake-docs `5d2a90ec`.

## 3. CLI flag or command

| Repo | Files and symbols |
| --- | --- |
| olake | `protocol/root.go` (`RootCmd.PersistentFlags()`), the command file in `protocol/`, `protocol/*_test.go`, `drivers/abstract/abstract.go` when drivers read it |
| olake-ui | `server/internal/constants/constants.go` (flag const, minimum driver version const), `server/internal/utils/version.go` (a `Supports<X>` gate), `server/internal/services/temporal/execute.go` (the args builder for that command), `models/dto/requests.go` when the user sets it, `server/internal/gitops/reconciler/job.go` for GitOps jobs, frontend `MIN_*_VERSION` in `ui/src/modules/ingestion/common/constants/constants.ts` and the settings component |
| olake-helm | Scheduled syncs are rebuilt by the worker: `worker/constants/constants.go` (flag consts), `worker/utils/utils.go` (`RevertUpdatesInSchedule`, `SetCatalogArgs`), `worker/utils/legacy.go`, `worker/types/types.go`. A sync flag added only in olake-ui is dropped from scheduled runs |
| olake-docs | `community/commands-and-flags.mdx`, `install/docker-cli.mdx`, `shared/commands/*` |
| ai-skills | `olake-protocol` `references/flags.md` and `cli.md` |

Past example: `--max-discover-threads`, olake `c4ec012f`.

## 4. Change to what is read, typed or written

Any change to rows, values, types, schema or state that an existing job would see after an upgrade.

| Repo | Files and symbols |
| --- | --- |
| olake | Gate the new behaviour on `constants.LoadedStateVersion` (`constants/state_version.go`); add an entry to `constants/state-versions.json` (owned by `@datazip-inc/state-version-owners`); compatibility rules in `tests/testutils/compatibility/` (`compatibility_rules.json`, `RULES.md`); `constants/state_version_test.go`; every writer the change reaches (arrow writer, legacy writer, Java `SchemaConvertor`, parquet) |
| olake-ui, olake-helm | None for the data itself. But both read files a sync writes: when the change alters their shape, those readers change too: `stats.json` (olake-ui `server/internal/services/etl/metrics.go`), `state.json` (olake-helm `worker/database/job.go` saves it after each sync), the result line (olake-helm `ExtractJSONAndMarshal` in `worker/utils/utils.go`), the log format (row 11). See [contracts.md](contracts.md) |
| olake-docs | Type mapping pages (`shared/config/<D>ToIcebergDatatypes.mdx`), feature pages, the release notes entry |
| ai-skills | Type mapping references of the driver skill; an agent-note in olake for a user-visible limitation |

Past example: MySQL temporal types, olake `3ef21459`.

## 5. New driver

| Repo | Files and symbols |
| --- | --- |
| olake | `drivers/<d>/` (`main.go`, `go.mod`, `internal/`, `resources/spec.json`, `README.md`, `docker-compose.yml`, `driver.mk`), `go.work`, `constants/constants.go` (`DriverType` and the driver lists that apply: `RelationalDrivers`, `ParallelCDCDrivers`, `DefaultAppendModeDrivers`, `DriversRequiringIncrementalFormatter`), `pkg/jdbc/jdbc.go`, `utils/spec/uischema.go` (`uiSchemaMap`), `tests/<d>/` and `tests/go.work`, `constants/state_version_test.go` driver list, `.github/workflows/release-approval.yml` matrix, `.github/workflows/test-preflight.yml` `REQUIRED_DRIVERS`; Dockerfile and Makefile only for cgo |
| olake-ui | Five driver lists: `server/internal/constants/constants.go` `SupportedSourceTypes`, `server/internal/utils/docker_utils.go` `defaultImages`, `ui/src/modules/ingestion/common/constants/constants.ts` (`CONNECTOR_TYPES`, `SOURCE_INTERNAL_TYPES`), `ui/src/modules/ingestion/common/utils/utils.ts`, `features/jobs/constants/constants.ts` `SOURCE_SUPPORTED_INGESTION_MODES`; icon `ui/src/assets/<D>.svg` and `assets/index.ts`; `connectorOptions.tsx` |
| olake-helm | None: the image name is generic |
| olake-docs | `connectors/<d>/` pages, `connectors/overview.mdx`, `shared/SupportedSources.mdx`, `sidebars.js`, pictures under `sources/<d>/` |
| ai-skills | A new `olake-driver-<d>` skill in `olake-go`, `tools/gen_matrix.py` for the compatibility matrix |

Past example: mssql, olake `18dba6f2`, olake-ui `c1eaaeab`.

## 6. Stream option

New or changed setting per stream in `streams.json` (selected or available streams).

| Repo | Files and symbols |
| --- | --- |
| olake | `types/catalog.go` (`StreamMetadata`, catalog merge and compare), `types/stream.go` (`DefaultStreamProperties`), `types/stream_configured.go` (accessor), `types/legacy_catalog.go` (old format conversion), `types/stream_defaults.go`, `types/interface.go`, the writers that use it (`destination/writers.go`, `destination/iceberg/iceberg.go`, `destination/iceberg/arrow-writer/`, `destination/iceberg/legacy-writer/`, `destination/parquet/parquet.go`), `constants/constants.go` when only some drivers support it, compatibility tests |
| olake-ui | Server passes stream JSON through unchanged. Frontend: under `ui/src/modules/ingestion/`: `common/types/streamTypes.ts`, `features/jobs/types/streamTypes.ts`, `features/jobs/stores/streamSelectionStore.ts`, `features/jobs/utils/streams.ts`, `features/jobs/components/streams/*`, `features/jobs/components/modals/BulkConfigureStreamsModal.tsx`, `features/jobs/components/SchemaConfiguration.tsx`, `features/jobs/pages/JobCreation.tsx` and `JobEdit.tsx`, `features/jobs/constants/constants.ts`, a `MIN_*_SOURCE_VERSION` gate and per-driver support in `common/constants/constants.ts` |
| olake-helm | None |
| olake-docs | `core/configs/streams-*.mdx`, feature pages, the job streams pictures under `getting-started/create-your-first-job/` |
| ai-skills | `olake-protocol` `references/streams.md` |

Past example: Kafka dedup keys, olake `b42b4fbe`, olake-ui `90653d34`, olake-docs `5a526b2a`.

## 7. UI API endpoint or model

| Repo | Files and symbols |
| --- | --- |
| olake-ui | `server/routes/router.go`, `server/internal/handlers/etl/*.go` (swagger annotations), `server/internal/services/etl/*.go`, `server/internal/models/dto/requests.go` and `response.go`, `server/internal/models/db.go` (GORM AutoMigrate adds columns; no rename or drop), `server/internal/database/*.go`, `server/docs/` (regenerated with `make swagger`), `api-contract.md` (by hand), `ui/src/config/apiConfig.ts`, `ui/src/common/types/apiTypes.ts`, `features/*/services/*Service.ts`, `features/*/hooks/queries` and `mutations`, Playwright page objects `ui/tests/pages/*`; GitOps validation shares the DTOs |
| olake-helm | Only when the worker reads the changed table or column (`worker/database/`) or calls the changed route (row 9, contracts) |
| olake-docs | `api/olake-ui-api.mdx` |
| ai-skills | `olake-ui-manage` `references/api.md` |

## 8. UI-only change

| Repo | Files and symbols |
| --- | --- |
| olake-ui | Feature folder under `ui/src/modules/<module>/features/`, its route and nav, Playwright flow and page objects |
| olake-docs | Every picture that shows the changed screen (`getting-started/create-your-first-job/*`, `jobs/*`, `features/*`), and the steps in the pages around them |
| ai-skills | `olake-ui-manage` when a flow or a button label changes |

Past example: Postgres `preserve_toast_values` locked after creation, olake-ui `aa6eb234`, olake-docs `747e9c4e`.

## 9. Temporal workflow, activity or payload

| Repo | Files and symbols |
| --- | --- |
| olake-ui | `server/internal/services/temporal/execute.go` (`ExecutionRequest`, workflow names), `indicator.go` (`IndicatorRequest`), `client.go` (schedules, workflow IDs), `operation.go`, `utils.go` |
| olake-helm | `worker/types/executor.go` (`ExecutionRequest`), `worker/types/types.go` (`IndicatorRequest`, `JobData`), `worker/temporal/workflow.go`, `activity.go`, `indicator_workflow.go`, `worker/temporal/worker.go` (registration), `worker/utils/legacy.go` (the old integer payload is still accepted) |
| ai-skills | `olake-helm-deploy` `references/task-lifecycle.md` |

Both sides keep their own copy of the structs: change them together and keep the old shape readable.
Past example: `IsAIAgent` in the payload, olake-ui `f3a5bbcf`, olake-helm `fe57813a`.

## 10. Worker env var or Helm value

| Repo | Files and symbols |
| --- | --- |
| olake-helm | `worker/constants/env.go`, `worker/constants/config/config.go` (default, required list), its consumer (`worker/executor/kubernetes/executor.go`, `pod.go`, `worker/executor/docker/executor.go`), `worker/utils/utils.go` `ignoredWorkerEnv` (in Docker mode every worker env var reaches driver containers unless listed here: list secrets), `helm/olake/values.yaml` (with a `# --` comment), `helm/olake/values.schema.json` (partial: covers `global`, `olakeUI`, `olakeWorker`, `jobIndexes`), `templates/olake-worker/configmap.yaml` or `olake-global-env.yaml`, `helm/olake/tests/*_test.yaml`, `OLAKE_README.md` via `make docs` (CI runs `make docs-check`) |
| olake-ui | `temporal-worker.environment` in `docker-compose-v1.yml` and `docker-compose.yml` when compose users need it |
| olake-docs | `install/kubernetes.mdx`, `shared/install/KubernetesHelmInstall.mdx`, `install/olake-ui/index.mdx` for compose |
| ai-skills | `olake-helm-deploy` `references/values.md`, `olake-ui-deploy` `references/settings.md` for compose |

Past example: `global.jobPodLabels`, olake-helm `4c0238c9`; S3 log storage, olake-ui `0e5fc357`, olake-helm `f303abe`, olake-docs `e278b333`.

## 11. Log line or error message

Log text is matched downstream, so a change to a message, a level or the log format can break other repos.

| Repo | Files and symbols |
| --- | --- |
| olake | The message; `utils/logger/logger.go` for format, keys or levels (`errorLinePattern` raises Java lines to error) |
| olake-ui | `server/internal/utils/log_utils.go` and `task_logs.go` (parse `level`, `time`, `message`), `ui/src/modules/ingestion/features/jobs/pages/JobLogs.tsx` (matches error and fatal) |
| olake-helm | `worker/utils/failure/failure.go` (`errorMarkers` ` FATAL `, ` ERROR `, `panic:`; out-of-memory markers), `worker/utils/utils.go` `ExtractJSONAndMarshal` (last JSON line of stdout, skips DEBUG lines) |
| olake-docs | Troubleshooting and runbook pages that quote the message |
| ai-skills | Every Common errors table that quotes the message: `git grep -n -F '<old message>'` in ai-skills |

## 12. Telemetry, encryption, GitOps

| Area | Files on each side |
| --- | --- |
| Telemetry | olake `utils/telemetry/telemetry.go` (`telemetry.json`, `user_id.txt`); olake-helm `worker/utils/telemetry/` (minimum CLI version, sync telemetry payload); olake-ui `server/internal/utils/telemetry/`, `handlers/etl/job.go` `UpdateSyncTelemetry`, `services/etl/metrics.go` (reads `stats.json`) |
| Encryption of stored configs | olake-ui `server/internal/utils/encryption.go` and olake-helm `worker/utils/encryption.go`: same `OLAKE_SECRET_KEY` scheme, change both |
| GitOps | olake-ui `server/internal/gitops/`; olake-helm `worker/temporal/indicator_workflow.go`, `olake.io/*` labels in `worker/constants/constants.go`, `helm/olake/templates/olake-ui/gitops-rbac.yaml`, `helm/olake/examples/gitops/`; olake-docs `install/gitops/`; ai-skills `olake-ui-gitops` |

## Every change

- A user-visible limitation or by-design behaviour: an agent-note in that repo's `agent-notes/` (format: `agent-notes/example.md`).
- Docs inside each changed repo (`README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `api-contract.md`, `worker/README.md` and any other `.md`): search for the changed name with `git grep -n -F '<changed name>' origin/<base> -- '*.md'` and update every section it finds.
- A change any ai-skills skill describes: that skill, found with `git -C <ai-skills> grep -n -F '<name of the field, flag or message>'`.
- A behaviour change users should know about: the olake-docs release notes for the next version (`release/ingestion/`).
