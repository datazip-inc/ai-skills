# Azure Blob / ADLS Gen2 storage

The two writers reach Azure differently: Iceberg only through a catalog that vends credentials,
Parquet with its own Azure fields.

## Iceberg

OLake writes to ADLS Gen2 through a REST catalog that vends credentials, such as Lakekeeper.
Docs: [Iceberg on Azure](https://olake.io/docs/writers/iceberg/azure).

1. Storage account with **Hierarchical namespace** on, and a container (`warehouse-dev`).
2. An Entra app registration (client id, tenant id, client secret) with **Storage Blob Data Owner** and
   **Storage Blob Delegator** on the storage account.
3. In Lakekeeper, a warehouse with storage type Azure, client credentials, the account name and the
   container as filesystem.
4. `destination.json`:

```json
{
  "type": "ICEBERG",
  "writer": {
    "catalog_type": "lakekeeper",
    "rest_catalog_url": "http://<LAKEKEEPER_HOST>:8181/catalog",
    "iceberg_s3_path": "<WAREHOUSE_NAME>",
    "rest_auth_type": "None",
    "s3_endpoint": "https://<STORAGE_ACCOUNT>.dfs.core.windows.net",
    "aws_region": "<REGION>"
  }
}
```

No storage keys in `destination.json`: Lakekeeper hands out short-lived SAS tokens. The Azure secret
lives only in Lakekeeper.

## Parquet

```json
{
  "type": "PARQUET",
  "writer": {
    "storage_type": "Azure",
    "azure_auth_type": "shared-key",
    "azure_storage_account_name": "<ACCOUNT>",
    "azure_storage_account_key": "<ACCOUNT_KEY>",
    "azure_container_name": "<CONTAINER>",
    "azure_path": "/olake"
  }
}
```

| `azure_auth_type` | Fields |
| --- | --- |
| `shared-key` | `azure_storage_account_name`, `azure_storage_account_key` |
| `sas-token` | `azure_storage_account_name`, `azure_sas_token` (needs create, write, list, delete) |
| `connection-string` | `azure_connection_string` |
| `managed-or-workload-identity` | `azure_storage_account_name`; optional `azure_client_id` for a user-assigned identity. The identity needs **Storage Blob Data Contributor**. |

Azurite (local emulator): `"azure_endpoint": "http://<HOST>:10000/<ACCOUNT>"`.
