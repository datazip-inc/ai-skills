# Battle script

A repeatable script, one per work order, that attacks a change from every side a user can reach.
It lives in the work folder and is never committed: the in-repo tests in the PR stay few, and this script holds everything else.

## Layout

```
~/.olake-dev/work/<id>/battle/
  cases.md                      the case table, approved with the work order
  battle.sh                     the cases; sources battle-lib.sh
  faults/F<NN>-R<n>.patch       one fault per requirement with an asserted case
  runs/<RUN_ID>/logs/           one log per command
  runs/<RUN_ID>/results.tsv     build, build_id (the commit or change id tested), case, scope, check, expected, got, verdict
  runs/<RUN_ID>/summary.txt     counts and the failed checks
```

## Case table

`cases.md` is one Markdown table, written before any code and shown with the work order:

| Column | Holds |
| --- | --- |
| case | `C01`, `C02`, ... |
| R | the requirement it checks, or `guard` for something that must not change |
| scope | `olake`, `ui` or `worker` |
| action | what the case does, in user terms |
| expected | the exact value: rows, columns, types, exit status, job status, message text |
| source | where the expected value comes from: the requirement, the seed data, or a build without the change |
| check | `asserted` (fails the run) or `shown` (reported only) |

An expected value read off the changed code is not a source.
Below the table, one line per edge variant that does not apply, with the reason.

## Edge variants

Cover each one the change can reach; past PRs broke on every one of these:

- Every sync mode the change touches: full refresh, incremental, CDC; the first sync without `--state`, then syncs with it.
- Every writer and destination the change touches: Iceberg legacy and arrow, Parquet; and every supported server version of the source.
- Values: null against missing against empty; the other spellings of one input (case, quotes, spaces, units); the largest, smallest and odd values of each type.
- Several changes in one batch; writes to the source while a sync runs; an insert, update and delete of the same row.
- Interrupt and resume: stop a sync mid-backfill and mid-CDC, rerun with the saved state, and check for no lost and no repeated rows.
- Mid-job changes: a column added, a stream added or removed, a setting changed between syncs.
- Every way it can fail for a user: a bad or conflicting setting, an unsupported mode, a missing permission or prerequisite, the source or destination going away mid-run.
  Each failure message is read and judged: it says what failed, why, what to do, and which stream, column or setting.

## battle.sh

```bash
#!/bin/bash
# Battle script for <work order id>: <one line on the change>.
. "${CLAUDE_SKILL_DIR}/scripts/battle-lib.sh"   # outside Claude Code: the path of this skill's scripts/ folder

battle_init "<work order id>"                    # reads the knobs, makes runs/$RUN_ID/
BIN=$(battle_build olake "$BRANCH_REF" postgres) # image olakego/source-postgres:battle-<id>, cached by change id or commit

case_C01() {                                     # R1: <action>
  run_cmd sync-1 docker run --rm -e IS_AI_AGENT -e AI_AGENT_NAME -e TELEMETRY_DISABLED ... "$BIN" sync ...
  check C01 olake "row count" "1000" "$(spark_count <db>.<table>)"
}

battle_run "$@"                                  # runs the cases in $CASES (default: all), writes results.tsv and summary.txt
```

Knobs, all optional: `BRANCH_REF` (default `WORKTREE`, the checkout's files with uncommitted edits), `STAGING_REF` (default `origin/staging`), `OLD_REF` (the latest release), `CASES`, `RUN_ID`, `SKIP_INFRA=1` (stacks already up), `CLEANUP=1`.
`battle_run` exits 1 only when an asserted check fails on a build that is not staging.
`-e NAME` with no value hands on the value of the shell: `battle-lib.sh` sets the two agent variables, and `TELEMETRY_DISABLED` is there only when the user set it.

## Per repo

- **olake:** the built image (`battle_build olake <ref> <driver>` runs `make docker.<driver>.build IMAGE_TAG=<label>` in an archive of the working tree or of a ref), the make stacks (`make olake.<driver>.start olake.destination.all.start`), and Spark for the result: `docker exec spark-iceberg spark-sql -e "<query>"` on the catalog `olake_iceberg`.
- **olake-ui:** the REST API of the stack `olake-e2e-test` deployed, with its `scripts/api-op.py` and the run directory's `olake.curl`; assert the API responses, job status and logs, and the destination tables.
- **worker:** the same API, plus worker faults: kill the worker container mid-sync, restart Temporal, interrupt and resume; assert job status, logs, saved state and the destination tables.

## Fault loop

Proves the script catches what it claims to.

1. Once the script first runs green: for each requirement with an asserted case, write `faults/F<NN>-R<n>.patch`, one small change to the branch that breaks only that requirement.
2. Apply it in a scratch worktree, build it under the label `fault-<NN>`, and run only that requirement's cases with `RUN_ID=fault-<NN>`.
3. At least one asserted check must fail. A fault no check catches means the script is wrong: fix the script, then rerun the fault.
4. Run the loop again for any requirement whose checks changed.

## Gotchas

- Stop a sync at its first `retry attempt[` line: it is already failing.
- The first sync runs without `--state`; `{}` as a state means state version 0, not "no state".
- Count live rows with `WHERE _op_type <> 'd'`.
- Postgres CDC tables need `REPLICA IDENTITY FULL`; drop the replication slots a case creates, since the test Postgres allows 10.
- Sort lists before comparing them.
- Check Spark's exit status: a failed read looks like an empty table.
- CDC applies only `filter_config`; the legacy `filter` string applies to the backfill only.
- Two CDC jobs on one Postgres source share its replication slot and race on it: give a second job incremental mode.
- Two OLake UI stacks on one machine share the `olake-network` network and reach each other's services: give each stack its own network and container names.
- Start a long run with `nohup` and follow its output file: a background task dies with the session.
- bash 3.2 skips an EXIT trap when a piped function returns: end `main` with an explicit `exit`.
- `docker exec -i` inside a `while read` loop reads the rest of the loop's input: feed the loop on fd 3.
- Check that an image exists after `make docker.<driver>.build`, or every run fails within seconds with "pull access denied".
