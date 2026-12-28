---
name: olake-memory-sizing
description: "Estimate or measure the memory one OLake sync needs (v0.9.1 or later): a safe container limit and the expected peak. Use for how much RAM, which machine size or how many threads a sync needs, or after OOMKilled, exit code 137 or java.lang.OutOfMemoryError."
metadata:
  parent: olake-protocol
  status: experimental
---

# Size the memory of a sync

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

`scripts/estimate_memory.py` computes the answer from a few facts about the tables. Do not read OLake code and do not
work the number out yourself.

## When to use

- The user asks for RAM, instance or container size, or how many threads fit a machine.
- A sync was killed for memory, or a backfill of large tables is planned.
- Not covered: slow syncs, and memory of the source database.

## Inputs to collect

Take what the user or their config files already say. `rows`, `avg` or, for Parquet files in S3, `row_group` missing: ask
first. Else run the script with the defaults, answer, and ask below the answer, in one message, for what is missing in the
first six rows, and for `changes` unless the table is `full_refresh` or Kafka. These are facts to look up, not the one-by-one
questions of `olake-protocol`.

| Input | Default | Where it comes from |
| --- | --- | --- |
| Source, destination, Iceberg writer | legacy writer | `type` in `source.json` and `destination.json`; `arrow_writes: true` is the arrow writer |
| `--release` | the latest | The image tag they run. Always ask, an older release can need twice as much. Not known: pass on the line `an older release needs more` too |
| Per table: `rows`, `avg` row bytes | | User, a sample of rows, or the query in [references/table-facts.md](references/table-facts.md) |
| `max`: largest row bytes, if there is a big text, JSON or binary column | 4 x `avg` | The same query |
| `partitions`: partition values in the table, if it is partitioned | 1 | Partition regex and the range of the data: 3 years by month is 37, by day 1096; two columns: multiply. In all rows of the sync together, never per file or thread |
| `sync_mode` per table | `full_refresh`; `strict_cdc` for Kafka | `selected_streams.json` |
| `state=yes` per table | no | Only when an earlier run finished the backfill of that table. A stopped backfill or a table added since is `no` |
| `changes`: rows that one run inserts, updates or deletes | 1% of `rows`, a guess; Kafka: leave it out | User: changes per hour x hours since the last run. When this run does the backfill of a CDC or incremental table, all such tables read afterwards what changed meanwhile: add the hours of these loads. Ask for them; not known: 28 hours per TB (10 MB/s) |
| `--threads` | 1 | `max_threads` in `source.json`; a config without it runs 3. Kafka: see its section in table-facts |
| `ratio`: written / source bytes | 0.5; legacy writer: 0.2 or 0.5, whichever needs more | A file of sample rows measures it: `sample=<FILE>`. Matters most for arrow, Parquet, and legacy tables with many columns |
| `cols` | 20 | Table; 2 when `normalization` is off, the default of MongoDB, Kafka and S3 JSON or XML |
| `chunk_partitions`: how many partition values 2 GB of the table hold, for a backfill | all | Measured, never guessed: step 3 |
| `wide`: columns with many different values, `texts`: how many of those are text or UUID, not numbers or dates, `nulls`: average share of NULL in them | 70% and half of `cols`, 0 | Only for partitioned tables: step 3 |
| `update_type` | `eq`; `append` for Kafka and S3 | `selected_streams.json`; `append` when `append_mode` is true |
| `primary_key`, SQL Server only: ask for it with the first six rows | yes | `no` when `source_defined_primary_key` of the stream in `available_streams.json` is missing or empty, or from the query: OLake then lists all pages of the table. It cannot on Azure SQL or without `VIEW DATABASE STATE`: leave `yes` there |
| `preserve_toast_values`, Postgres CDC only | no | `update_method` in `source.json` |
| `--max-file-size-mb`, `--destination-buffer-size` | | Only when set: `max_file_size_mb` in `destination.json`, the flag of the `sync` command |

- Postgres rows over 2 KB, Oracle and DB2 tables with a LOB, MongoDB, and S3 files in Parquet, `.gz` or over 2 GB need one
  more fact (`stored`, `row_group` or `file_rows`): read the section of that source in table-facts even when rows and sizes
  are known. When nobody can look `stored` up, use 200 for Oracle and DB2, else a quarter of `avg`, and say so.
- Legacy writer with `eq`, and the Iceberg files not in S3 or MinIO: give the script 1.7 times the `changes`. Tell the user the
  number before that, and whether it is a guess.
- Legacy writer, no partitions, and the same rows change many times in one run: count each row once, but give at least 1M.
- A filter only matters because fewer rows are read: give `rows` after the filter.
- `write_properties` of the Iceberg destination with a row group over 128 MB: the script does not know it and the limit is
  too low. Say so and offer the test of step 6.

## Steps

1. Rows or sizes unknown: read only the introduction and the section of the user's source in
   [references/table-facts.md](references/table-facts.md) and give the user the query to run. Give the script all
   tables: a smaller one can need more, so none can be left out.
2. Run the script with one `--stream` per table. `--help` lists every key.
   ```bash
   python3 scripts/estimate_memory.py --source postgres --destination iceberg --threads 4 \
     --stream "name=orders,rows=120M,avg=850,max=20K,cols=18,partitions=36,sync_mode=cdc,state=yes,changes=2M"
   ```
   Read all lines it prints. Add `--arrow` for the arrow writer. With a file of sample rows (`.jsonl` or `.csv`),
   `sample=<FILE>` replaces `avg`, `max`, `cols`, `wide`, `texts`, `nulls` and `ratio`. Only when the user asks how many threads
   fit a machine: run it with 2, 4 and 8, and give the largest that fits.
3. The line `not measured:` names facts that decide the limit and that nobody gave.
   - `row_group`: for Parquet files in S3 the limit is too low without it. Ask for it before you answer. Not known: give the
     rows of the largest file, which is never too low.
   - `topic_partitions`: how many partitions a Kafka topic has. Ask for it. Without it the limit can be several times too high.
   - `wide`, `texts`, `chunk_partitions` of a partitioned table: answer with the limit for the defaults and say that it can
     be several times too high. Only when the user listed the columns, and more than half are text or UUID or nearly all
     hold values that never repeat, the defaults are too low: give the number of text columns as `texts` and all columns as
     `wide`. Put in no other guess, not even from a description like "in time order". Add a query from "Partitioned tables"
     in [references/table-facts.md](references/table-facts.md) for every fact and table in that line of the first run,
     with the names of the user's table and columns filled in; mark the names you do not know. The user cannot open the
     files of this skill and does not know its keys: say what each number counts. Then run the script again with the
     results.
4. Answer in simple English, in about 200 words without the queries: one limit, where to set it, the release and `max_threads`
   it is for, what decides it, the defaults you assumed (the `read:` lines, with the ratio), the options of the `lower with`
   line unless the user has more memory than the limit, and your questions. No key of the script, no rule that does not apply.
   - Which limit: step 5. With the one `with caps`, take the numbers `with caps` of every line and leave the expected peak out.
   - `each part alone, without caps:` what decides, for example: "The backfill, the first copy of the whole table, needs 6 GB
     with 4 threads. After it, the same run reads what changed meanwhile: 7 GB for 13 million changed rows. So 7 GB." With the
     limit `with caps`, name the part without any number. For one table more threads change only the backfill. No such line:
     name a cause only when a run without it gives less.
   - `if more rows change:` the number of changes is a guess. Say so, for how many the limit is, and what more of them need.
   - Name other thread counts only when the user asks or has less memory than the limit, or when `lower with` lists them.
   - An entry `measured, at best` is no setting, never offer its number: the limit can fall so far once that fact is measured.
     `chunk_partitions`: step 3. `ratio`, only when `lower with` lists it: ask the user to save about 1,000 random rows or
     messages (200 when they are over 100 KB) of each large table to a file of its own, not rows that stand together, and give
     the full command for it (Kafka: in table-facts). Run the script with `sample=<FILE>` to see the ratio in the `read:` line,
     then again with all facts from before and each `ratio` on its own table only.
   - Before you advise any of these numbers, run the script with that option or number of changes: it has its own limit and caps.
5. Say where to set the limit.
   - Sync started with `docker run`: the line `with caps` is the limit, with all options it prints. Go and Java normally
     use up to twice what they need before they clean up; `GOMEMLIMIT` and `-Xmx` tell them to do it earlier, so a much
     smaller container is safe. The options belong together: say so, and that without the caps it takes the `memory limit`.
     No such line: the `memory limit`, without caps.
   - Not known how it starts: the `memory limit`, one line on the options `with caps` for `docker run`, and ask.
   - Helm: the line `memory limit`, as `global.jobProfiles.<JOB_ID>.resources.limits.memory` (`olake-helm-deploy`). A
     variable in `global.env` reaches the pods of all jobs, so use the line `with caps` only when this is the only job.
   - `run_sync.sh` of `olake-protocol`: the same as with `docker run`, as `--memory <LIMIT>m
     --env GOMEMLIMIT=<GOMEMLIMIT>MiB --env JAVA_TOOL_OPTIONS=-Xmx<XMX>m`.
   - The Docker Compose UI sets no limit, and Java then takes up to 75% of the memory of the whole machine: give the sync a
     machine of its own with the `memory limit`, or run it with `run_sync.sh`.
6. A line `estimates:` means that the release was not tested, and that its code changed much, its own memory tests allow more,
   or it could not be read: give the line as a table, with the last estimate as the limit, and the reason from the line `for OLake`.
   A line `test:` means that the limit is safe but can be far too high: say why (it is large, a fact is missing, or the
   release was not tested) and offer to measure the sync for a closer one, with the minutes of the line. Say what it does
   and wait for a yes:
   - It reads the tables from the source once more, up to all of them (a replica is fine). Not while the job itself runs, and
     never two tests at once.
   - It writes them to test tables beside the real ones and drops those, so the login of the destination has to be allowed
     to create and drop tables. The files of dropped Iceberg tables stay in the storage, a full copy: the user deletes them.
   - It needs Docker and the memory of the limit on this machine, and free disk for a local destination.
   ```bash
   python3 scripts/measure_sync.py --config <CONFIG_DIR> --source postgres --release <TAG> \
     --docker-options="--memory=28000m -e GOMEMLIMIT=1175MiB -e JAVA_TOOL_OPTIONS=-Xmx22049m"
   ```
   The options are those of step 5, and `--network` or `-v` when the sync needs them (the test copies only the JSON files:
   a certificate in the config folder needs `-v <CONFIG_DIR>/<CERT_FILE>:/mnt/config/<CERT_FILE>:ro`), and `--user 0:0` when
   the container cannot read or write a folder. Placeholders like `${PASSWORD}` in the configs: add `--secrets <SECRETS_FILE>`,
   the file `run_sync.sh` uses. Run it in the background and pass on its `min left` (Kafka: the messages read so far). Answer
   with its `limit from the test` and all options it prints, and with the folders to delete that it names. When the `test:` line
   says what to add for the changes, add it to each number, also after a second test; more than the estimate: keep the estimate.
   On a tested release
   a limit from the test above the estimate changes nothing: the sync just passed in the estimate, keep that. When it
   `stopped after` some chunks, it saw the oldest rows only: say so, and where newer rows are larger or in more partitions,
   measure with `--whole`. Still more than the user can spare: offer a second test with all numbers at two thirds, but `-Xmx`
   as it is for the arrow writer. It gives a lower limit, or it is killed and the limit from the first one stays. Without a
   yes the last estimate stays the limit.
   Kafka: the test reads each topic from its first message to the last one of now, in a consumer group of its own, so the
   offsets of the job do not move. Run step 2 for the test with `rows` = all messages the topics hold, and take its
   options and minutes. A job that reads less per run needs no more than the test says. When it read clearly fewer
   messages than the topics hold, keep the estimate.
7. No `test:` line: say nothing about a test, except for `write_properties`. When the limit is above 12 GB, say that it can be
   far too high, and how to get a closer one: run the next real sync with it and look at `docker stats` (Kubernetes:
   `kubectl top pod`) many times. For runs with as many changes, 1.2 x the highest value and 0.5 GB more is enough.
   `GOMEMLIMIT` and `-Xmx` together go down by the same share as the limit: lower the larger one down to the size of the
   smaller, then both. With the arrow writer lower `GOMEMLIMIT` first, down to half of `-Xmx`, then both.

## Verify

- During the sync, `docker stats` (Kubernetes: `kubectl top pod`) stays under the limit. The peak is normally 40 to 90% of it, less for small tables.

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| `OOMKilled`, `exit code 137`, `exit code: 137`, `Sync failed due to insufficient memory`, `:50051: connect: connection refused` | Go and the JVM together passed the limit. When only Java was killed, the sync hangs, with that last message or without one, and `docker inspect` shows `OOMKilled` true: stop the container | Estimate again with the real largest row, partition and change counts; set that limit. Killed after the backfill: more rows changed than expected. Advise 1.5 times the limit it was killed at for the next run, and ask how many rows changed for an exact one |
| `java.lang.OutOfMemoryError` | The JVM heap is 75% of the limit and was too small. The sync can hang after it: stop the container | Estimate again with the real partition and change counts; set that limit |
| `NOT CHECKED against its code` from the script | The network is blocked, the tag does not exist, or OLake moved the code the script reads or runs its memory tests with other sizes | Check the tag. The limit is that of the release the line names and a quarter more, too low only if OLake raised a size by more: say so with the number, and offer the test when there is a `test:` line |

## Next

- Killed at the estimated limit: raise it by half (with caps, all of the numbers), and read [references/memory-model.md](references/memory-model.md) to
  see which part of the memory grew.
- Other errors: `olake-troubleshoot`.

## Rules

- Give the limit from the script, never less. A machine needs 2 GB more than the limit.
- The limit is for one release and these tables: tell the user to ask again before an OLake upgrade, and when a table grows a
  new large column, more partitions or many more changes per run.
- The first run after a table goes from `eq` to `pos` or `dv` converts its old equality deletes in Java: add 0.3 GB per
  million rows changed since its backfill to the limit, and with caps the same to `-Xmx`.
- `/tmp` of the container has to be on disk: Parquet files are written there first, and a `tmpfs` counts as memory.
- One sync per container: add the limits of syncs that run at the same time.
- On a table that already holds data, also after a stopped backfill, new partitions or another destination need
  `clear-destination` and a backfill: say so, ask first, and size that backfill (`state=no`).
- Read single keys of a config (`jq .max_threads source.json`), never print it. Give a sample file to the script without
  opening it, and have the user delete it afterwards.
