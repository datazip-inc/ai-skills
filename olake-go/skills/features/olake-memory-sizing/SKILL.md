---
name: olake-memory-sizing
description: "Estimate or measure the memory one OLake sync needs (v0.9.1 or later): a safe container limit and the expected peak. Use for how much RAM, which machine size or how many threads a sync needs, or after OOMKilled, exit code 137 or java.lang.OutOfMemoryError."
metadata:
  parent: olake-protocol
  status: experimental
---

# Size the memory of a sync

Step 0: decide whether the person uses OLake (their own setup or data) or changes OLake's code (code paths, a PR, a code checkout). If neither shows and the prompt reports a problem or asks for a change, do not answer yet: ask "Using OLake" or "Changing OLake's code" with your question tool and wait (no tool: ask only that and stop); a plain question just gets its answer. Never offer a user a code change or a PR; a developer needs the `olake-dev` skills before code work. Rule: `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

`scripts/estimate_memory.py` computes the answer from a few facts about the tables. Do not read OLake code and do not work the number out yourself. `${CLAUDE_SKILL_DIR}` is this skill's folder; outside Claude Code, use the folder this SKILL.md is in.

## When to use

- The user asks for RAM, instance or container size, or how many threads fit a machine.
- A sync was killed for memory, or a backfill of large tables is planned.
- Not covered: slow syncs, and memory of the source database.

## Inputs to collect

Take what the user or their config files already say. `rows` or `avg` missing, for Kafka also the partitions of the topics, for Parquet files in S3 also `row_group`: ask first, with the query of step 1 and not one of your own, and give no number yet, not even as an example. Else run the script with the defaults, answer, and ask below the answer, in one message, for what is missing in the first seven rows, and for `changes` unless the table is `full_refresh` or Kafka. These are facts to look up, not the one-by-one questions of `olake-protocol`.

| Input | Default | Where it comes from |
| --- | --- | --- |
| Source, destination, Iceberg writer | legacy writer | `type` in `source.json` and `destination.json`; `arrow_writes: true` is the arrow writer |
| `--release` | the latest | The image tag they run. Always ask, without a reason. Not known: pass on the line `an older release needs more`; no such line: do not say that older ones need more |
| `--threads` | 3, as in OLake | `max_threads` in `source.json`. Only for Kafka: the partitions of all selected topics together, and the number of each topic as its `topic_partitions`. Its `max_threads` counts only when `threads_equal_total_partitions` in `source.json` is `false` or missing, and in the OLake UI it is on by default. So ask a Kafka user, and say with every lower thread count that it needs `false`. No other source has this setting: do not mention it |
| Per table: `rows`, `avg` row bytes | | User, a sample of rows, or the query in [references/table-facts.md](references/table-facts.md) |
| `max`: largest row bytes, if there is a big text, JSON or binary column | 4 x `avg` | The same query |
| `partitions`: partition values in the table, if it is partitioned | 1 | Partition regex and the range of the data: 3 years by month is 37, by day 1096; two columns: multiply. In all rows of the sync together, never per file or thread |
| `sync_mode` per table | `full_refresh`; `strict_cdc` for Kafka | `selected_streams.json`; in a `streams.json`: `stream.sync_mode` of the table under `streams` |
| `state=yes` per table | no | Only when an earlier run finished the backfill of that table. A stopped backfill or a table added since is `no` |
| `changes`: rows that one run inserts, updates or deletes | 1% of `rows`, a guess; Kafka: leave it out | User: changes per hour x hours since the last run. When this run does the backfill of a CDC or incremental table, all such tables read afterwards what changed meanwhile: add the hours of these loads. Ask for them; not known: 28 hours per TB (10 MB/s) |
| `ratio`: written / source bytes | 0.5; legacy writer: 0.2 or 0.5, whichever needs more | A file of sample rows measures it: `sample=<FILE>`. Matters most for arrow, Parquet, and legacy tables with many columns |
| `cols` | 20 | Table; 2 when `normalization` is off, the default of MongoDB, Kafka and S3 JSON or XML |
| `chunk_partitions`: how many partition values 2 GB of the table hold, for a backfill | all | Measured, never guessed: step 3 |
| `wide`: columns with many different values, `texts`: how many of those are text or UUID, not numbers or dates, `nulls`: average share of NULL in them | 70% and half of `cols`, 0 | Only for partitioned tables: step 3 |
| `update_type`, Iceberg only | `eq`; `append` for Kafka and S3 | `selected_streams.json`; not there: `default_stream_properties` of the stream in `available_streams.json`; `append` when `append_mode` is true. Without the files: `dv` with a Unity catalog or for Databricks, `pos` with a Horizon catalog, for Snowflake or Dremio, or with `preserve_toast_values` |
| `files_on_s3`, Iceberg only | yes | `no` when the files of the tables are not in S3 or MinIO: a changed row then needs more |
| `primary_key`, SQL Server only: ask for it with the first seven rows | yes | `no` when `source_defined_primary_key` of the stream in `available_streams.json` is missing or empty, or from the query: OLake then lists all pages of the table. It cannot on Azure SQL or without `VIEW DATABASE STATE`: leave `yes` there |
| `preserve_toast_values`, Postgres CDC only | no | `update_method` in `source.json` |
| `--max-file-size-mb`, `--destination-buffer-size` | | Only when set: `max_file_size_mb` in `destination.json`, the flag of the `sync` command |

- Postgres rows over 2 KB, Oracle and DB2 tables with a LOB, MongoDB, and S3 files in Parquet, `.gz` or over 2 GB need one more fact (`stored`, `row_group` or `file_rows`): read the section of that source in table-facts even when rows and sizes are known. When nobody can look `stored` up, use 200 for Oracle and DB2, else a quarter of `avg`, and say so. The size of Parquet or `.gz` files divided by their rows is `stored`, never `avg`: ask for `avg` too, not known: 4 x `stored`.
- S3 files in CSV, JSON or XML: `row_group=0`.
- Legacy writer, no partitions, and the same rows change many times in one run: count each row once, but give at least 1M.
- A filter only matters because fewer rows are read: give `rows` after the filter.
- `write_properties` of the Iceberg destination with a row group over 128 MB: the script does not know it and the limit is too low. Say so and offer the test of step 6.

## Steps

1. Rows or sizes unknown: read only the introduction and the section of the user's source in [references/table-facts.md](references/table-facts.md) and give the user the query to run. Give the script all tables: a smaller one can need more, so none can be left out.
2. Run the script with one `--stream` per table. `--help` lists every key.
   ```bash
   python3 ${CLAUDE_SKILL_DIR}/scripts/estimate_memory.py --source postgres --destination iceberg --threads 4 \
     --stream "name=orders,rows=120M,avg=850,max=20K,cols=18,partitions=36,sync_mode=cdc,state=yes,changes=2M"
   ```
   Read all lines it prints. Add `--arrow` for the arrow writer. With a file of sample rows (`.jsonl` or `.csv`), `sample=<FILE>` replaces `avg`, `max`, `cols`, `wide`, `texts`, `nulls` and `ratio`. Only when the user asks how many threads fit a machine: run it with 1, 2, 4, 8 and 16, then with the numbers between the last that fits and the first that does not, and give the largest that fits.
3. Two lines say that a fact is missing which nobody but the user can look up. Without them ask for none of these facts.
   - `too low for Parquet files:` ask how many rows the largest row group has before you answer. Not known: give the rows of the largest file as `row_group`, which is never too low.
   - `not measured:` the limit is rarely too low, but it can be far too high. Say this and nothing more about where it will end: "<LIMIT> GB until we know more. With your answers it can fall to about <NUMBER> GB; before that nobody can say how far." <NUMBER> is the one after `about`, for a limit `with caps` the one `with caps`. Ask for every fact and table of that line. The user cannot open the files of this skill and does not know its keys: write the query out, with the names of the user's table and columns filled in, mark the names you do not know, and say what each number counts.
     - `wide` (with `texts` and `nulls`), `chunk_partitions`: the queries of "Partitioned tables" in [references/table-facts.md](references/table-facts.md).
     - `topic_partitions`: how many partitions the Kafka topic has.
     - `ratio`: ask the user to save about 1,000 random rows or messages (200 when they are over 100 KB) of the table to a file of its own, not rows that stand together, with the full command for it (Kafka: in table-facts). Run the script with `sample=<FILE>` to see the ratio in the `read:` line, then again with all facts from before and each `ratio` on its own table only.

     Then run the script again with the results. Put in no guess for them, not even from a description like "in time order". Only when the user listed the columns, and more than half are text or UUID or nearly all hold values that never repeat, the defaults are too low: give the number of text columns as `texts` and all columns as `wide`.
4. Answer in simple English and in this form, in about 150 words without queries and commands. Leave out a line that has nothing to say, and add none of your own. No key of the script, no rule that does not apply.
   ```
   **Memory limit: <X> GB** for OLake <RELEASE> with <N> threads. <With `not measured:` the sentence of step 3.>
   **Set it:** <where, or the full command: step 5>
   **Why:** <what decides it, in one or two sentences>
   **I assumed:** <what the user did not say, from the `read:` lines: no partitions, columns, largest row, ratio, changes, files in S3. Iceberg without config files, also: no Unity or Horizon catalog, and no Snowflake, Dremio or Databricks that reads the tables>
   **Less memory:** <only what the `lower with` line lists, and all of it: it can hold the other writer and no partitions. No such line, or the user has more memory: leave this out>
   **Please tell me:** <the questions, the one that can change the limit most first>
   ```
   - The limit is the number that fits how the sync starts: step 5. With the one `with caps`, take the numbers `with caps` of every line and leave the expected peak out.
   - `each part alone, without caps:` what decides, for example: "The backfill, the first copy of the whole table, needs 6 GB with 4 threads. After it, the same run reads what changed meanwhile: 7 GB for 13 million changed rows. So 7 GB." With the limit `with caps`, name the part without any number. For one table more threads change only the backfill. No such line: name a cause only when a run without it gives less.
   - `if more rows change:` the number of changes of the tables it names is a guess. Say so, for how many the limit is, and what more of them need. No such line: give no number for more changes.
   - Name other thread counts or the other writer only when `lower with` lists them, or when the user asks or has less memory than the limit.
   - Before you advise any of these numbers, run the script with that option or number of changes: it has its own limit and caps.
5. Say where to set the limit.
   - Sync started with `docker run`: the line `with caps` is the limit, with all options it prints. Go and Java normally use up to twice what they need before they clean up; `GOMEMLIMIT` and `-Xmx` tell them to do it earlier, so a much smaller container is safe. The options belong together: say so, and that without the caps it takes the `memory limit`. No such line: the `memory limit`, without caps.
   - Not known how it starts: the `memory limit`, one line on the options `with caps` for `docker run`, and ask.
   - Helm, Kubernetes, a pod: the line `memory limit`, never the caps first, as `global.jobProfiles.<JOB_ID>.resources.limits.memory` (`olake-helm-deploy`; worker v0.4.1 or later). A new profile takes nothing over from profile `0` or `global.jobMapping`: copy the `nodeSelector`, `tolerations` and `affinity`. A variable in `global.env` reaches the pods of all jobs, so use the line `with caps` only when this is the only job.
   - `run_sync.sh` of `olake-protocol`: the same as with `docker run`, as `--memory <MB>m --env GOMEMLIMIT=<GOMEMLIMIT>MiB --env JAVA_TOOL_OPTIONS=-Xmx<XMX>m`.
   - `JAVA_TOOL_OPTIONS` is already set: add `-Xmx` to its value, a second one would replace it.
   - The Docker Compose UI sets no limit, and Java then takes up to 75% of the memory of the whole machine: give the sync a machine of its own with the `memory limit`, or run it with `run_sync.sh`.
6. A line `estimates:` means that the release was not tested, and that its code changed much, its own memory tests allow more, or it could not be read: give the line as a table, with the last estimate as the limit, and the reason from the line `for OLake`. A line `test:` means that the limit is rarely too low but can be far too high: say why (it is large, a fact is missing, or the release was not tested) and offer to measure the sync for a closer one, with the minutes of the line. Say what it does and wait for a yes:
   - It reads the tables from the source once more, up to all of them (a replica is fine). Not while the job itself runs, and never two tests at once.
   - It writes them to test tables beside the real ones and drops those, so the login of the destination has to be allowed to create and drop tables. The files of dropped Iceberg tables stay in the storage, a full copy: the user deletes them.
   - It needs Docker, free disk for a local destination, and the memory of the limit, free. When this machine has less, the script says with which options it can try: the sync passes and gives a lower limit, or it is killed and the estimate stays.
   ```bash
   python3 ${CLAUDE_SKILL_DIR}/scripts/measure_sync.py --config <CONFIG_DIR> --source postgres --release <TAG> \
     --docker-options="--memory=28000m -e GOMEMLIMIT=1175MiB -e JAVA_TOOL_OPTIONS=-Xmx22049m"
   ```
   The options are those of step 5, and `--network` or `-v` when the sync needs them (the test copies only the JSON files: a certificate in the config folder needs `-v <CONFIG_DIR>/<CERT_FILE>:/mnt/config/<CERT_FILE>:ro`, AWS keys of this machine `-v $HOME/.aws:/tmp/.aws:ro` or `-e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN`, without the values: the script prints the options), and `--user 0:0` when the container cannot read or write a folder. Placeholders like `${PASSWORD}` in the configs: add `--secrets <SECRETS_FILE>`, the file `run_sync.sh` uses. Run it in the background and pass on its `min left` (Kafka: the messages read so far). Answer with its `limit from the test` and all options it prints, and with the folders to delete that it names. When the `test:` line says what to add for the changes, add it to each number, also after a second test; more than the estimate: keep the estimate. On a tested release a limit from the test above the estimate changes nothing: the sync just passed in the estimate, keep that. When it `stopped after` some chunks, it saw the oldest rows only: say so, and where newer rows are larger or in more partitions, measure with `--whole`. Still more than the user can spare: offer a second test with all numbers at two thirds, but `-Xmx` as it is for the arrow writer. It gives a lower limit, or it is killed and the limit from the first one stays. Without a yes the last estimate stays the limit. Kafka: the test reads each topic from its first message to the last one of now, in a consumer group of its own, so the offsets of the job do not move; a cluster with ACLs has to allow it: `<consumer_group_id>_memtest_<TIME>`. Run step 2 for the test with `rows` = all messages the topics hold, and take its options and minutes. A job that reads less per run needs no more than the test says. When it read clearly fewer messages than the topics hold, keep the estimate.
7. No `test:` line: say nothing about a test, except for `write_properties`. When the limit is above 12 GB, say that it can be far too high, and how to get a closer one: run the next real sync with it and look at `docker stats` (Kubernetes: `kubectl top pod`) many times. For runs with as many changes, 1.2 x the highest value and 0.5 GB more is enough. `GOMEMLIMIT` and `-Xmx` together go down by the same share as the limit: lower the larger one down to the size of the smaller, then both. With the arrow writer lower `GOMEMLIMIT` first, down to half of `-Xmx`, then both.

## Verify

- During the sync, `docker stats` (Kubernetes: `kubectl top pod`) stays under the limit. The peak is normally 40 to 90% of it, less for small tables.

## Common errors

| Error | Cause | Fix |
| --- | --- | --- |
| `OOMKilled`, `exit code 137`, `exit code: 137`, `Sync failed due to insufficient memory`, `:50051: connect: connection refused` | Go and the JVM together passed the limit. When only Java was killed, the sync hangs, with that last message or without one, and `docker inspect` shows `OOMKilled` true: stop the container | Estimate again with the real largest row, partition and change counts; set that limit. Not above the limit it was killed at: a fact is wrong, so advise 1.5 times that limit (with caps, all of the numbers) for the next run and ask for the facts you assumed. Killed after the backfill: more rows changed than expected, ask how many |
| `java.lang.OutOfMemoryError` | The JVM heap is 75% of the limit and was too small. The sync can hang after it: stop the container | Estimate again with the real partition and change counts; set that limit. Not above the one it failed at: 1.5 times that one, and ask for the facts you assumed |
| `NOT CHECKED against its code` from the script | The network is blocked, the tag does not exist, or OLake moved the code the script reads or runs its memory tests with other sizes. It has these tests from v1.2.7, so an older tag is always `NOT CHECKED` | Check the tag. The limit is that of the release the line names and a quarter more, too low only if OLake raised a size by more: say so with the number, and offer the test when there is a `test:` line |

## Next

- Killed at the estimated limit: [references/memory-model.md](references/memory-model.md) says which part of the memory can grow.
- Other errors: `olake-troubleshoot`.

## Rules

- Give the limit from the script, never less. A machine needs 2 GB more than the limit.
- The limit is for one release and these tables: tell the user to ask again before an OLake upgrade, and when a table grows a new large column, more partitions or many more changes per run.
- The first run after a table goes from `eq` to `pos` or `dv` converts its old equality deletes in Java: add 0.3 GB per million rows changed since its backfill to the limit, and with caps the same to `-Xmx`.
- `/tmp` of the container has to be on disk: Parquet files are written there first, and a `tmpfs` counts as memory.
- One sync per container: add the limits of syncs that run at the same time.
- On a table that already holds data, also after a stopped backfill, new partitions or another destination need `clear-destination` and a backfill: say so, ask first, and size that backfill (`state=no`).
- Read single keys of a config (`jq .max_threads source.json`), never print it. Give a sample file to the script without opening it, and have the user delete it afterwards.
