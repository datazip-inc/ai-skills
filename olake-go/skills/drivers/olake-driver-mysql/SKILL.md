---
name: olake-driver-mysql
description: "Connect MySQL to OLake (self-hosted, RDS, Aurora, Cloud SQL): source.json, grants, CDC from the binlog (log_bin, binlog_format ROW, binlog_row_image FULL). Use when the source is MySQL or MariaDB, or on binlog, GTID or grant errors."
metadata:
  parent: olake-driver-abstract
  status: experimental
---

# MySQL source

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

Image: `olakego/source-mysql:<tag>`. Sync modes: `full_refresh`, `incremental`, `cdc`, `strict_cdc`.
The run (`check`, `discover`, `sync`) is in `olake-protocol`.

## When to use

- The source is MySQL: self-hosted, Docker, RDS, Aurora, Cloud SQL, Azure.
- `check` fails on a MySQL host, or reports failed binlog prerequisites.

## Inputs to collect

Ask only for what is missing. Never echo a password or key back.

| Input | Example | Where it comes from |
| --- | --- | --- |
| Where does it run? | RDS, Aurora, Cloud SQL, self-hosted, Docker | User. Managed clouds pick the grants and binlog settings (prerequisites). |
| `hosts`, `port` | `db.internal`, `3306` | User. From a container, `localhost` is the container: use `host.docker.internal` or the Docker network service name. |
| `database` | `shop` | User |
| `username`, `password` | `olake_user`, `<PASSWORD>` | User or DBA |
| Changes needed: deletes, near real time? | yes / no | User. Yes: CDC. No: `Standalone` with `incremental` or `full_refresh`. |
| SSL mode, SSH tunnel? | `require`, bastion host | User. `ssl.mode` `disable`, `require`, `verify-ca` or `verify-full`. |

## Prerequisites

- [ ] Every mode: `GRANT SELECT ON <database>.* TO '<user>'@'%';`
- [ ] CDC only, checked by `check` (`prerequisites` list):
  - `log_bin` = `ON`
  - `binlog_format` = `ROW`
  - `binlog_row_image` = `FULL`
  - `GRANT REPLICATION CLIENT, REPLICATION SLAVE ON *.* TO '<user>'@'%';`
  - Recommended: `binlog_row_metadata` = `FULL`, binlog retention of 7 days or more
    (`binlog_expire_logs_seconds = 604800`).
- [ ] Managed hosts (RDS, Aurora, Cloud SQL) set these in the parameter group or flags, and RDS sets
      retention with `CALL mysql.rds_set_configuration('binlog retention hours', 168);`.

## Steps

1. Write `source.json` in the config folder (example below). Every field:
   [references/config.md](references/config.md).
2. `check` the source, then `discover` (`olake-protocol` steps 2 to 4).
3. In `selected_streams.json`, set the sync mode per stream (`incremental` also needs `cursor_field`).
4. Sync, then rerun with `--state` (`olake-protocol` steps 6 and 8).

```json
{
  "hosts": "<HOST>",
  "port": 3306,
  "database": "<DATABASE>",
  "username": "<USERNAME>",
  "password": "<PASSWORD>",
  "update_method": { "type": "Standalone" },
  "max_threads": 3
}
```

CDC: replace `update_method` with `{ "type": "CDC", "initial_wait_time": 120 }`. If no change arrives
within `initial_wait_time` seconds, the run logs `no records found in given initial wait time, try
increasing it` and ends.

## Verify

- `check` prints `"status":"SUCCEEDED"`; with CDC, every `prerequisites` entry with `"required": true` has `"passed": true`.
- Row count on the destination equals `SELECT COUNT(*) FROM <table>` on the source.
- CDC: insert a row, rerun with `--state`, and find it on the destination with `_op_type` = `c`.

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| `required CDC prerequisites not met: binlog_format` (or `log_bin`, `binlog_row_image`, `binlog_access`) | Server setting or grant missing | Set it as in Prerequisites; managed hosts: parameter group, then reboot. |
| `transactions needed after the saved GTID checkpoint have been purged` | Binlog retention shorter than the pause between syncs | `clear-destination` for the streams, then sync; raise retention. |
| `MySQL server UUID changed from ... to ...` | State points at another server (failover, restore) | Reconnect to the original server, or `clear-destination` and re-sync. |
| `connection refused` to `localhost` | `localhost` is the OLake container | `host.docker.internal` or the host IP. |

## Next

- The run, reruns and state: `olake-protocol`.
- Sync modes in general: `olake-driver-abstract`.
- Destination setup: `olake-destination-abstract`, then the destination skill.
- Source column types and what they become: [references/type-mapping.md](references/type-mapping.md).

## Rules

- Changing binlog settings may need a restart on self-hosted servers: the user decides when.
- Use `<PASSWORD>` placeholders; never print secrets.
