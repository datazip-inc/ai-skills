# olake-docs map

Where olake-docs documents each part of OLake, so the impact map can name every page and picture a change affects.
olake-docs is the `datazip-inc/olake-docs` repo, base branch `master`.
Paths are relative to its root; pages under `docs/`, pictures under `static/img/docs/` (referenced in pages as `/img/docs/...`).
A page or picture that is not found has moved: find it by its file name (`git ls-tree -r --name-only origin/master | grep <name>`).

## Contents

- How the docs follow the code
- Sources
- Destinations
- UI, API, install, CLI
- Release notes and runbooks
- Rules for a docs change

## How the docs follow the code

Nothing in the docs is generated from the code: field tables, JSON examples and pictures are written by hand.

- A field's label in the docs is its `title` in `spec.json`, since the UI renders each form field from that title.
  A change to a `title`, `required` or `default` in any `spec.json` always needs a docs change, and usually a new form picture.
- Two scripts help find what changed (they default to `--ref origin/master`; pass `--ref origin/staging` for olake):
  - `node scripts/integrations/changes-since-checkpoint.mjs [--patch]`: what changed in olake specs, `constants/`, `types/stream*.go`, `drivers/abstract/` and olake-ui's `ui/src/modules/ingestion/` since `scripts/integrations/CHECKPOINT.json`.
  - `node scripts/integrations/spec-labels.mjs`: the UI field labels, flagging a required field with no default whose label never appears in the docs.

## Sources

Every source has the same layout.

| Driver | Pages | Config field docs | Pictures (`static/img/docs/`) |
| --- | --- | --- | --- |
| postgres | `connectors/postgres/index.mdx`, `connectors/postgres/setup/*.mdx` | Table "Field / Description / Example" in `index.mdx`, UI and CLI tabs; CLI JSON in `shared/config/PostgresSourceConfig.mdx`; SSL in `shared/config/SourceSSLModeDetails.jsx` | `sources/postgres/postgres-config.webp`, `postgres-test-conn.webp`, `sources/olake-source-postgres.webp`, `cdc/postgres/*` |
| mysql | `connectors/mysql/index.mdx`, `connectors/mysql/setup/*.mdx` | Same; `shared/config/MySQLSourceConfig.mdx`, `MySQLToIcebergDatatypes.mdx` | `sources/mysql/mysql-config.webp`, `mysql-test-conn.webp`, `sources/olake-source-mysql.webp`, `cdc/mysql/*` |
| mongodb | `connectors/mongodb/index.mdx`, `cdc_setup.mdx`, `setup/local.mdx` | Same; `shared/config/MongoDBSourceConfig.mdx` | `sources/mongodb/source-config.webp`, `mongo-test-conn.webp` |
| mssql | `connectors/mssql/index.mdx` | Same; `MSSQLSourceConfig.mdx`, `MSSQLToIcebergDatatypes.mdx` | `sources/mssql/source-config.webp`, `mssql-test-conn.webp` |
| oracle | `connectors/oracle/index.mdx`, `setup/generic.mdx` | Same; `OracleSourceConfig.mdx`, `OraclePermissions.mdx` | `sources/oracle/oracle-config.webp` |
| db2 | `connectors/db2/index.mdx` | Same; `DB2SourceConfig.mdx` | `sources/db2/source-config.webp` |
| kafka | `connectors/kafka/index.mdx` | Same; `KafkaSourceConfig.mdx`, `shared/IndexStorageNote.mdx` | `sources/kafka/kafka-config.webp` |
| s3 | `connectors/s3/index.mdx` | Same; `S3SourceConfig*.mdx` (per format, IAM) | `sources/s3/source_config.webp` |

Also check for any source change:

- `connectors/overview.mdx`, `shared/SupportedSources.mdx`, `core/configs/source.mdx`.
- `install/docker-cli.mdx`: CLI config per source, certificate mounts, streams config.
- Integration guides `integrations/<source>-to-<destination>.mdx`, built from partials in `shared/integrations/sources/<driver>/` and listed in `shared/integrations/registry.ts`; checked with `node scripts/integrations/check.mjs`.
  Their pictures are under `integrations/<pair>/`.

## Destinations

| Writer | Pages | Config field docs | Pictures |
| --- | --- | --- | --- |
| Iceberg, Glue | `writers/iceberg/catalog/glue.mdx` | `GlueIcebergWriterConfig.mdx`, `...UIConfigDetails.mdx`, `...CLIConfigDetails.mdx`, `awsCredentialDescriptions.jsx` | `iceberg/catalog/glue/glue-config.webp` |
| Iceberg, Hive and JDBC | `writers/iceberg/catalog/hive.mdx`, `jdbc.mdx` | `Hive*` and `JDBC*IcebergWriter{UI,CLI}ConfigDetails.mdx` | `iceberg/hive/hive_ui.webp`, `iceberg/jdbc/jdbc_ui.webp` |
| Iceberg, REST and its catalogs (Lakekeeper, Nessie, Polaris, Unity, Horizon, BigLake, S3 Tables) | `writers/iceberg/catalog/rest.mdx`, `integrations/catalogs/*.mdx` | `RESTIcebergWriter*`, `<Catalog>IcebergWriter{UI,CLI}ConfigDetails.jsx` | `iceberg/catalog/rest/rest_<catalog>_<auth>_ui.webp`, `iceberg/catalog/unity/*` |
| Iceberg, other | `writers/iceberg/azure.mdx`, `gcp.mdx`, `partitioning.mdx` | Prose | `adls/*` |
| Parquet | `writers/parquet/config.mdx`, `gcs.mdx`, `local.mdx`, `partitioning.mdx`, `permission.mdx` | Tables in `config.mdx`; `S3Config*.mdx`, `LocalParquetConfig.mdx`, `DockerParquetConfig.mdx` | `s3/s3-destination.webp`, `s3/azure-*.webp`, `s3/s3-partition-*.webp`, `s3/GCS-*.webp` |

## UI, API, install, CLI

| Topic | Pages | Pictures |
| --- | --- | --- |
| UI screens: jobs, streams, sources, destinations, settings | `getting-started/creating-first-pipeline.mdx`, `olake-ui.mdx`, `quickstart.mdx`, `job-level-properties.mdx`, `alerts-and-notifications.mdx`, `playground.mdx`; `features/schema.mdx`; `understanding/terminologies/olake.mdx`, `general.mdx` | `getting-started/create-your-first-job/*`, `terminologies/*`, `jobs/*`, `features/*` |
| UI API | `api/olake-ui-api.mdx` | `api/swagger_ui.webp` |
| UI install with docker compose, GitOps | `install/olake-ui/index.mdx`, `offline-environments-*.mdx`, `install/gitops/*.mdx`, `shared/install/DockerCompose*.mdx` | `install/*` |
| Helm and Kubernetes | `install/kubernetes.mdx`, `install/kubernetes-olake-go-only.mdx`, `shared/install/KubernetesHelmInstall.mdx`, `fusion/install/*` | `install/*` |
| CLI commands and flags, config files | `community/commands-and-flags.mdx`, `install/docker-cli.mdx`, `shared/commands/*`, `core/configs/state.mdx`, `streams-legacy.mdx`, `streams-migration.mdx`, `writer.mdx` | `getting-started/create-your-first-job/cli-*.webp` |
| Monitoring | `monitoring-and-observability/metrics.mdx` | - |

## Release notes and runbooks

- Release notes: `release/ingestion/vX.Y.Z.mdx` and `release/ingestion/overview.mdx`, written by hand per release.
- Runbooks: `runbooks/<topic>/*.mdx`, checked by `node scripts/runbooks/check.mjs`.
- Troubleshooting: `writers/*/troubleshoot*.mdx`.

## Rules for a docs change

- Starts only after the user approves the docs part of the work order.
- A new page needs an entry in `sidebars.js`: pages are listed by hand.
- Pictures: `.webp`, under 100 KB, lowercase with hyphens for new files; keep the current name when retaking a picture.
- A form picture is retaken from a running OLake UI of the version under change, with the same fields filled as in the old picture.
- Check locally: `npm install`, `npm run clear`, `CI=true npm run build` (broken links fail it), `npm run typecheck`, `npm run lint:content <paths>`; plus `node scripts/integrations/check.mjs` when integration pages changed.
- Commands written for people never carry `IS_AI_AGENT` or `X-OLAKE-AI-AGENT-NAME` (`AGENTS.md` of olake-docs).
- olake-docs has no PR template; the PR description names the code PRs it documents.
