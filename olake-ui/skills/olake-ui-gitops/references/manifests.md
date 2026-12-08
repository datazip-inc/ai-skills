# Manifests

One manifest describes one OLake entity: a source, a destination, a job, or the stream selection of one job (`streams`).
The fields are the same in both modes; only the wrapper differs.
Read from olake-ui v0.9.3 (`server/internal/gitops/file/manifest.go`, `kubernetes/controller.go`, `reconciler/validate.go`, `reconciler/streams.go`) and the chart's `helm/olake/examples/gitops/` at `olake-0.0.36`.

## Contents

- Fields of each kind
- Destination config
- File mode: JSON files
- Kubernetes mode: labelled ConfigMaps and Secrets
- Stream selection
- Identity and names

## Fields of each kind

| Kind | Fields | Notes |
| --- | --- | --- |
| `source` | `name`, `type`, `version`, `config` | The body of `POST /sources`. `config` is the driver config, as a JSON object or a JSON string |
| `destination` | `name`, `type`, `version`, `config` | The body of `POST /destinations` |
| `job` | `name`, `source`, `destination`, `frequency`, optional `activate` and `advanced_settings` | `source` and `destination` are the OLake name of the source and destination, or their numeric id as a string. `frequency` is a cron expression and is required. `activate` defaults to `true`; `false` keeps the schedule paused. `advanced_settings` takes the keys of the API (`olake-ui-manage`, references/behaviours.md, Advanced settings) |
| `streams` | `job`, the job it belongs to, and the selection | See Stream selection |

Every manifest also carries:

| Field | Value |
| --- | --- |
| `projectId` | `"123"`, the only project OLake UI has |
| `userId` | The id of an existing OLake user, on source, destination and job only. The admin user created at install is the first user; list the users with `curl -s -K ~/olake/api/olake.curl http://localhost:8000/api/v1/users` |

Build `config` from the driver's spec at the chosen version, as in `olake-ui-manage` steps 2 and 3 (this plugin), never from memory: an unknown key is ignored silently.
The source `version` must be v1.0.0 or later, or every job of the source fails (Stream selection).

## Destination config

Two things differ from a source, in both modes:

- `config` wraps the writer's keys: `{"type": "ICEBERG", "writer": {...}}`, or `"PARQUET"`.
  The inner `type` is upper case; the outer `type` of the manifest is lower case (`iceberg`, `parquet`).
  A flat `config` fails the connection test with `invalid destination type has been passed []`.
- `version` is a driver release tag, the same tags as a source's.
  There is no destination image: the writer runs inside the source driver's image.

```json
{
  "kind": "destination",
  "projectId": "123",
  "userId": 1,
  "name": "lake",
  "type": "iceberg",
  "version": "v1.2.2",
  "config": {
    "type": "ICEBERG",
    "writer": {
      "catalog_type": "jdbc",
      "jdbc_url": "jdbc:postgresql://catalog:5432/iceberg",
      "jdbc_username": "iceberg",
      "jdbc_password": "${env:CATALOG_PASSWORD}",
      "iceberg_s3_path": "s3a://warehouse/olake"
    }
  }
}
```

The keys under `writer` above are an example, and not a full config; take them from the destination spec.

## File mode: JSON files

One JSON object per file, with the fields above at the top level, plus `kind`.
`projectId` and `userId` may be strings or numbers.

```json
{
  "kind": "source",
  "projectId": "123",
  "userId": 1,
  "name": "pg_prod",
  "type": "postgres",
  "version": "v1.2.2",
  "config": {
    "host": "postgres",
    "port": 5432,
    "database": "app",
    "username": "olake",
    "password": "${env:PG_PASSWORD}"
  }
}
```

The keys under `config` above are an example; take them from the spec.
A destination has the same shape, with `"kind": "destination"`, its `type` (for example `iceberg`), and a `config` built from the destination spec: see Destination config.

```json
{
  "kind": "job",
  "projectId": "123",
  "userId": 1,
  "name": "orders_sync",
  "source": "pg_prod",
  "destination": "lake",
  "frequency": "0 */6 * * *",
  "activate": true
}
```

```json
{
  "kind": "streams",
  "projectId": "123",
  "job": "orders_sync",
  "streams": {
    "selected_streams": {
      "public": [
        {
          "stream_name": "orders",
          "sync_mode": "cdc",
          "normalization": true
        }
      ]
    }
  }
}
```

Rules:

- olake-ui reads every `*.json` file in the folder and in every folder under it, for example one folder per job.
  Files whose name starts with `.` are skipped, which leaves out the state file.
- The file name and folder do not matter; only `kind` and `name` (for streams, `job`) do.
- The folder holds only manifests and the state file: any other `*.json` file is parsed as a manifest, and fails.
- A file is read 5 seconds after its last change.
- A top-level `reconcileRequest` (string or number) asks for a re-sync without any other change; it is not part of the config.
- A file that is not valid JSON, has an unknown `kind`, or lacks `name` (for streams, `job`) gets no status and no failure indicator.
  The only record is the olake-ui log line `parse /etc/olake/gitops/<file>: <reason>`.

## Kubernetes mode: labelled ConfigMaps and Secrets

Each object carries two labels and three `data` keys.
olake-ui watches only its own namespace, and only objects labelled `olake.io/managed: "true"`.

| Kind | Object | `data` keys | `config` holds |
| --- | --- | --- | --- |
| `source` | ConfigMap or Secret | `projectId`, `userId`, `config` | The source fields, as one JSON object |
| `destination` | ConfigMap or Secret | `projectId`, `userId`, `config` | The destination fields |
| `job` | ConfigMap only | `projectId`, `userId`, `config` | The job fields |
| `streams` | ConfigMap only | `projectId`, `job`, `config` | The `selected_streams` object itself, without a `streams` wrapper |

Every `data` value is a string: quote `"123"` and `"1"`.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: pg-prod
  labels:
    olake.io/managed: "true"
    olake.io/kind: source
data:
  projectId: "123"
  userId: "1"
  config: |
    {
      "name": "pg_prod",
      "type": "postgres",
      "version": "v1.2.2",
      "config": {
        "host": "pg.prod.internal",
        "port": 5432,
        "database": "app",
        "username": "olake",
        "password": "${secrets:pg-creds#password}"
      }
    }
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: orders-sync
  labels:
    olake.io/managed: "true"
    olake.io/kind: job
data:
  projectId: "123"
  userId: "1"
  config: |
    {
      "name": "orders_sync",
      "source": "pg_prod",
      "destination": "lake",
      "frequency": "0 */6 * * *",
      "activate": true
    }
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: orders-sync-streams
  labels:
    olake.io/managed: "true"
    olake.io/kind: streams
data:
  projectId: "123"
  job: orders-sync                 # the job's ConfigMap name
  config: |
    {
      "selected_streams": {
        "public": [
          {
            "stream_name": "orders",
            "sync_mode": "cdc",
            "normalization": true
          }
        ]
      }
    }
```

A destination looks like the source, with `olake.io/kind: destination`.
A source or destination can be a Secret instead, with the same labels and the same keys under `stringData`, when its whole config must stay out of a ConfigMap.
To keep the config in git and only the credentials out of it, use secret references (references/secret-refs.md) in a ConfigMap instead.
When a ConfigMap and a Secret of the same name both exist, the ConfigMap is used.
Never write the `olake.io/phase` or other status annotations in a manifest: olake-ui writes them (SKILL.md, Status).
The one annotation for the user is `olake.io/reconcile-request`.

## Stream selection

The selection is the `selected_streams` object that discover returns: namespaces, each with a list of stream entries.
Take it from a discover of the source (`olake-ui-manage` step 6: its `data.selected_streams`), keep the streams to sync, and set `sync_mode` on each.
Every other key of an entry (`normalization`, `cursor_field`, `selected_columns`, `partition_regex` and more) is the driver's; write only keys a discover returned, never from memory.

- `selected_streams` must hold at least one namespace; an empty one is refused (`streams config has no selected_streams`).
- The old full catalog, with a `streams` list, is refused: `legacy streams config (streams[]) is not supported; keep only selected_streams (streams v2)`.
- olake-ui discovers the source itself and merges the selection with it, so the manifest never holds the available streams.
  A selected stream that the source no longer has is dropped.
- With `"selected_columns": {"columns": [], "sync_new_columns": true}`, columns added to the source later join the selection on the next merge.
- `job` names the job: in file mode by its OLake `name`, in Kubernetes mode by the name of the job's ConfigMap; in both modes its numeric OLake id works too.

## Identity and names

- A source, destination or job is matched to its OLake entity by `name` inside the config.
  Changing `name` creates a new entity and leaves the old one in OLake, no longer managed.
- A job's `source` and `destination` refer to the OLake `name` inside the source or destination manifest, not to the file or object name.
- In Kubernetes mode every entity has two names: the object name (`metadata.name`) and the OLake `name` inside `config`.
  They usually differ, because an object name cannot hold `_` and OLake names often do (`orders-sync` and `orders_sync`).
  A job's `source` and `destination` take the OLake name; a streams object's `job` takes the job's object name.
  A streams object with the job's OLake name there raises no error: it never gets a status, and the job stays `Pending`.
- Renaming an object, with `name` unchanged, keeps the entity; only the indicator's name changes.
- Kubernetes object names: 63 characters or fewer, or the failure indicator cannot be created.
  Indicators cut names, so two objects of one kind need different first characters within: 43 for a source, 38 for a destination, 46 for a job, 42 for a streams object.
- OLake names are unique per kind in the project, as in the UI.
