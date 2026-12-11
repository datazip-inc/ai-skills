# MinIO storage

Both writers talk to MinIO through the S3 API ([s3.md](s3.md)), plus an endpoint.

- The endpoint is an address reachable from the OLake container: a service name on the same Docker
  network (`http://minio:9000`), or `host.docker.internal`. Not `localhost`.
- The region can be any value (`us-east-1`).
- The bucket must exist before `check`.
- The keys need list, get, put and delete on `<bucket>/<path>/*`.
- Browse files: MinIO console at `http://localhost:9001` (or `MINIO_CONSOLE_PORT` on the local stack).

## Iceberg

| Field | MinIO | AWS S3 |
| --- | --- | --- |
| `s3_endpoint` | `http://minio:9000` | leave out |
| `s3_path_style` | `true` (OLake sets it whenever `s3_endpoint` is set) | leave out |
| `s3_use_ssl` | `false` for `http://`, `true` for `https://` | leave out |
| `aws_region` | `us-east-1` (any value) | the bucket's region |
| `aws_access_key`, `aws_secret_key` | MinIO user's keys | keys, or leave out for the instance role / default chain |
| `aws_session_token` | — | temporary credentials only |

The catalog reads the same files: its own storage settings must point at the same bucket. In the local
stack both use `minio:9000` and keys `admin` / `password`.

## Parquet

The [S3](s3.md#parquet) fields plus `"s3_endpoint": "http://<MINIO_HOST>:9000"` and the MinIO keys.
