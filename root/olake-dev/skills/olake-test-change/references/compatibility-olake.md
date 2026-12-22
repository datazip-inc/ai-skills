# Backward compatibility in olake

Checks that a job synced by an older release keeps the same output after it moves to the change.
Applies when the impact map touches what an existing job reads, types or writes, or its state or catalog.

## The harness

`tests/testutils/compatibility/` runs two sides for each baseline release, writer (Iceberg legacy and arrow, Parquet) and mode (CDC, incremental):

- reference: every sync on the baseline image;
- upgrade: the first load on the baseline, then `discover --catalog` and every sync with state on the change's image (`olakego/source-<driver>:local`).

After each sync (insert, update with a schema change, delete) it compares row counts, the schema, the counts per `_op_type`, every row, and the Iceberg metadata.
Its `README.md` and `RULES.md` hold the details; read them before adding a rule.

## Where each part runs

- The harness on every affected driver and baseline runs in CI, not locally (section "On CI, after the push").
- Locally, one upgrade run (step 2): a sync on the previous version, then a sync on the change.

## Steps

1. Make the harness see the change: extend the driver's seed data in `tests/<driver>/<driver>_util_test.go` (the tables and rows its `ExecuteQuery` creates; `seedColumns` in mysql and db2) so that CI runs it through the changed path.
   A change the seed data never reaches passes the harness without being tested.
2. Upgrade run, as a case of the battle script, for each affected driver: a sync on the previous version, then a sync on the change, the way a user upgrades.
   - Previous version: the latest release (`git describe --tags --abbrev=0 origin/master`), image `olakego/source-<driver>:<tag>`.
   - Through the CLI, or the UI when the change is in olake-ui or the worker too (`compatibility-ui.md`, section 2).
   - Sync on the previous version. Then change the source (insert, update, delete, and a schema change when the change touches types), and sync on the branch build with the same `state.json` and destination, after `discover --catalog` on the branch build.
   - Check against the work order, never against the changed code: the sync resumes from the saved state, the new and changed rows arrive with no duplicates and none lost, and the rows written before the upgrade keep their values and types unless a requirement changes them.
3. Old rows or old jobs that behave differently after the upgrade, with no requirement that says so, mean the change alters what existing jobs get. Gate it:
   - In the code: `if constants.LoadedStateVersion > <N> { <new behaviour> } else { <old behaviour> }`, where `<N>` is the current latest state version.
   - A new entry in `constants/state-versions.json`: the next `state_version`, its `release_tag`, the `drivers` it gates (`*` for all), and a `note` on what changed for users.
   - A `Version <N+1>` item in the "Version History" comment of `constants/state_version.go`.
   - Unit test cases on both sides of the gate, each setting `constants.LoadedStateVersion = tc.stateVersion`.
4. Rerun the upgrade run until it gives the expected behaviour.
5. Prove the gate: a fault that removes it must make the upgrade run fail.
6. An intended difference that the user approved as a requirement goes in `tests/testutils/compatibility/compatibility_rules.json` (`min_baseline`, `type_only`, `assert_value_from` or `exclude_below`, with a `note`). No other difference may be ruled away.

## On CI, after the push

`olake-pr` handles these, since they write to GitHub:

- The harness on every driver and baseline: a PR into `staging` does not run it on its own (only a PR into `master` does), so start it with `gh workflow run tests.yml --repo datazip-inc/olake-go --ref <branch>`, no `baseline` for all of them. It runs `backward-compatibility-with-old-releases`; record its result in the PR.
- The integration suite runs on the PR itself, once the `integration_tests` environment is approved.
- A new state version: the `release_tag` is a pre-release tag cut from the PR, as the harness `README.md` says ("Adding a state version in a PR"), and the state-version code owners must approve `constants/state-versions.json`.
