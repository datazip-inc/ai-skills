# Google Cloud Storage

The service account needs `roles/storage.objectAdmin` on the bucket. The two writers reach GCS
differently: Iceberg through the catalog or Google credentials, Parquet through the S3 API.

## Iceberg

| Catalog | `iceberg_s3_path` | Credentials |
| --- | --- | --- |
| `biglake` | `gs://<bucket>` | `gcp_service_account_json` in `destination.json` ([biglake.md](../../../olake-destination-iceberg/references/catalogs/biglake.md)) |
| `hive` (Dataproc Metastore) | `gs://<bucket>/<path>` | Application Default Credentials in the container |

Hive on GCS: mount a service-account key and point ADC at it:

```bash
docker run --rm -e IS_AI_AGENT=true -e AI_AGENT_NAME=<agent> -v "<CONFIG_DIR>:/mnt/config" -v "<KEY_FILE>:/mnt/gcp/key.json:ro" \
  -e GOOGLE_APPLICATION_CREDENTIALS=/mnt/gcp/key.json \
  olakego/source-<source>:<tag> sync ...
```

On GKE or a GCE VM, Workload Identity or the VM service account works without a key. Leave all S3
fields out. Docs: [Iceberg on Google Cloud](https://olake.io/docs/writers/iceberg/gcp).

## Parquet

S3 interoperability: create HMAC keys for the service account
([HMAC keys](https://cloud.google.com/storage/docs/authentication/hmackeys)), then

```json
{
  "type": "PARQUET",
  "writer": {
    "s3_bucket": "<GCS_BUCKET>",
    "s3_region": "<BUCKET_LOCATION>",
    "s3_path": "/olake",
    "s3_endpoint": "https://storage.googleapis.com",
    "s3_access_key": "<HMAC_ACCESS_ID>",
    "s3_secret_key": "<HMAC_SECRET>"
  }
}
```
