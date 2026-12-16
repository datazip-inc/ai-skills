---
description: Set up an OLake POC end to end, from a source to Iceberg or Parquet, and verify the data
argument-hint: "[source] to [destination], e.g. postgres to iceberg"
---

Run an OLake POC for: $ARGUMENTS

1. Load the `olake-protocol` skill and follow it. Ask only for the inputs that are still missing, one
   question at a time, as its Inputs to collect section says; with no destination given, offer the
   local Iceberg stack from `olake-destination-iceberg`.
2. Load only the driver and destination skills for this combination.
3. Run every stage with `${CLAUDE_PLUGIN_ROOT}/skills/olake-protocol/scripts/run_sync.sh` and report its summary, not the logs.
4. Finish with `olake-protocol` step 7: verify, then hand the user the tables, row counts on both
   sides, and the engine and queries to look at the data themselves.
5. Ask the user whether later questions in this folder should load the OLake skills too. On a yes, run
   `${CLAUDE_PLUGIN_ROOT}/skills/olake-protocol/scripts/olake_init.sh <project folder> --run-mode cli --config-dir <CONFIG_DIR>`
   and report the files it wrote.
