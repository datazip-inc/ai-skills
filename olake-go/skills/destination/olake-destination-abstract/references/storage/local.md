# Local disk storage

## Parquet

With `storage_type` `S3` (the default) and no `s3_bucket` / `s3_region`, files stay on local disk at
`local_path`.

```json
{ "type": "PARQUET", "writer": { "local_path": "/mnt/config/output" } }
```

Use a path under `/mnt/config` so files land in the mounted host folder; any other path is lost when
the container exits.
