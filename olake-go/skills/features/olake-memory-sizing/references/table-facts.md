# Get the table facts from each source

Give the user the query for their source to run themselves. Queries read statistics or a small sample, except the ones
marked "full scan": those belong on a replica or in a quiet hour, and so does a sample of 1% of many TB. Pass the results to `estimate_memory.py --stream`:
`rows`, `avg` and `max` (bytes per row), `stored` (bytes the source stores per row, when it compresses them), `cols`.

A few huge rows can decide the memory of a table with a large text, JSON or binary column, so ask for `max` whenever
such a column exists. A sample can miss the largest row: take the limit of the application if the user knows it. When
`max` is over 1 MB, ask for `big` too, the number of rows over 1 MB.

A table that the database compresses (SQL Server `DATA_COMPRESSION`, MySQL `ROW_FORMAT=COMPRESSED`, DB2 `COMPRESS YES`):
the row size of its query is `stored`. Take `avg` from a file of sample rows.

An empty answer from a `SAMPLE` or `TABLESAMPLE` query means a small table: use `stored` as `avg`.

## Postgres

```sql
SELECT t.rows, s.avg, s.max,
       -- before PostgreSQL 14 OLake reads more than 2 GB in one piece when the table without its TOAST data is larger than that
       ((CASE WHEN current_setting('server_version_num')::int >= 140000 THEN t.size
         ELSE greatest(t.heap, t.size / greatest(1, t.heap / 2147483648)) END) / greatest(t.rows, 1))::bigint AS stored,
       (SELECT count(*) FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped) AS cols
FROM pg_class c,
     LATERAL (SELECT sum(greatest(p.reltuples, 0))::bigint AS rows, sum(pg_table_size(p.oid)) AS size,
                    sum(pg_relation_size(p.oid)) AS heap FROM pg_class p
              WHERE p.oid = c.oid AND c.relkind <> 'p' OR p.oid IN (SELECT relid FROM pg_partition_tree(c.oid) WHERE isleaf)) t,
     LATERAL (SELECT avg(octet_length(sampled::text))::bigint AS avg, max(octet_length(sampled::text)) AS max
              FROM (SELECT * FROM <SCHEMA>.<TABLE> TABLESAMPLE SYSTEM (1) LIMIT 2000) sampled) s
WHERE c.oid = '<SCHEMA>.<TABLE>'::regclass;

-- full scan, for a large column (json and jsonb: octet_length(<BIG_COLUMN>::text))
SELECT max(octet_length(<BIG_COLUMN>)) AS max, count(*) FILTER (WHERE octet_length(<BIG_COLUMN>) > 1000000) AS big
FROM <SCHEMA>.<TABLE>;
```

- `rows` of `0`: the owner of the table runs `ANALYZE <SCHEMA>.<TABLE>` first, or count them (full scan).
- PostgreSQL 11 and older have no `pg_partition_tree`: leave out the condition from `OR` on, and ask for each partition. In
  the `chunk_partitions` query write `SYSTEM (10)`.

## MySQL

```sql
SELECT TABLE_ROWS AS row_count, AVG_ROW_LENGTH AS avg,
       (SELECT COUNT(*) FROM information_schema.COLUMNS c
        WHERE c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME) AS cols
FROM information_schema.TABLES t WHERE TABLE_SCHEMA = '<DATABASE>' AND TABLE_NAME = '<TABLE>';

SELECT MAX(LENGTH(<BIG_COLUMN>)) AS max, SUM(LENGTH(<BIG_COLUMN>) > 1000000) AS big FROM <TABLE>;   -- full scan
```

`TABLE_ROWS` is an estimate that was up to 19% too low in tests. Take the number as it is from the user, and give the
script 30% more `rows`.

## MongoDB

```javascript
const s = db.<COLLECTION>.stats(); print(s.count, s.avgObjSize, s.storageSize / s.count);   // rows, avg, stored
// full scan; above 100,000 documents { $sample: { size: 5000 } } as first stage makes it light, then use only max
db.<COLLECTION>.aggregate([{ $group: { _id: null, max: { $max: { $bsonSize: "$$ROOT" } },
  big: { $sum: { $cond: [{ $gt: [{ $bsonSize: "$$ROOT" }, 1000000] }, 1, 0] } } } }]);
```

DocumentDB and MongoDB before 4.4 have no `$bsonSize`. This reads the documents into the shell, so take a sample of a large
collection (`aggregate([{ $sample: { size: 5000 } }])` in place of `find()`). The old shell `mongo` calls it `Object.bsonsize(d)`:

```javascript
let max = 0, big = 0;
db.<COLLECTION>.find().forEach(d => { const n = bsonsize(d); max = Math.max(max, n); big += n > 1000000; }); print(max, big);
```

`cols` with normalization on is the number of top-level fields.

## Oracle

```sql
SELECT num_rows, avg_row_len AS stored,
       (SELECT COUNT(*) FROM all_tab_columns c WHERE c.owner = t.owner AND c.table_name = t.table_name) AS cols
FROM all_tables t WHERE owner = '<SCHEMA>' AND table_name = '<TABLE>';

SELECT AVG(LENGTH(<LOB_COLUMN>)), MAX(LENGTH(<LOB_COLUMN>)) FROM <SCHEMA>.<TABLE> SAMPLE BLOCK (1);
```

An empty `num_rows` means no statistics: the owner of the table gathers them with `DBMS_STATS.GATHER_TABLE_STATS`, or count
the rows (full scan). `avg_row_len` leaves out LOB data. Give it as `stored`, and as `avg` its sum with the average length of every LOB column.
`LENGTH` of a CLOB counts characters: double it for text that is not mostly English.

## SQL Server

```sql
SELECT SUM(p.rows) AS row_count, SUM(a.used_pages) * 8192 / NULLIF(SUM(p.rows), 0) AS avg,
       (SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID('<SCHEMA>.<TABLE>')) AS cols,
       CASE OBJECTPROPERTY(OBJECT_ID('<SCHEMA>.<TABLE>'), 'TableHasPrimaryKey') WHEN 1 THEN 'yes' ELSE 'no' END AS primary_key
FROM (SELECT partition_id, rows FROM sys.partitions WHERE object_id = OBJECT_ID('<SCHEMA>.<TABLE>') AND index_id < 2) p
JOIN (SELECT container_id, SUM(used_pages) AS used_pages FROM sys.allocation_units GROUP BY container_id) a
  ON a.container_id = p.partition_id;

SELECT MAX(DATALENGTH(<BIG_COLUMN>)) FROM <SCHEMA>.<TABLE> TABLESAMPLE (1 PERCENT);
```

## DB2

```sql
SELECT CARD, AVGROWSIZE AS STORED, COLCOUNT FROM SYSCAT.TABLES WHERE TABSCHEMA = '<SCHEMA>' AND TABNAME = '<TABLE>';
SELECT AVG(LENGTH(<LOB_COLUMN>)), MAX(LENGTH(<LOB_COLUMN>)) FROM <SCHEMA>.<TABLE> TABLESAMPLE SYSTEM (1);
```

- `AVGROWSIZE` leaves out LOB data. Give it as `stored`, and as `avg` its sum with the average length of every LOB column.
- `-1` in `CARD` or `AVGROWSIZE` means no statistics: run `RUNSTATS ON TABLE <SCHEMA>.<TABLE>` first.

## Kafka

`rows` is the number of messages one sync reads. The first sync of a job reads all that the topic holds: size that one
too, and give the larger limit. `client.properties` holds the login of a secured cluster; leave both
options out for an open one.

```bash
kafka-get-offsets --bootstrap-server <BROKER> --command-config client.properties --topic <TOPIC>
kafka-console-consumer --bootstrap-server <BROKER> --consumer.config client.properties --topic <TOPIC> \
  --partition 0 --offset earliest --max-messages 500 --timeout-ms 30000 > sample.jsonl
kafka-console-consumer --bootstrap-server <BROKER> --consumer.config client.properties --topic <TOPIC> \
  --partition 0 --offset <OFFSET_OF_PARTITION_0_MINUS_500> --max-messages 500 --timeout-ms 30000 >> sample.jsonl
```

Kafka before 3.0 has the first one as `kafka-run-class kafka.tools.GetOffsetShell --broker-list <BROKER> --topic <TOPIC>`.
It prints one line per partition of the topic: their number is `topic_partitions`, and their offsets added up
are `rows` for a first sync. Then `--stream "rows=<MESSAGES>,topic_partitions=<PARTITIONS>,sample=sample.jsonl,cols=2"`, without `cols=2`
when normalization is on.
The sample has to be the first and the last 500 messages: in 1,000 that stand together the values of open sessions or orders
come back all the time, and their columns would not count.
`threads_equal_total_partitions: true` in `source.json` ignores `max_threads`: `--threads` is then the number of
partitions of all selected topics. Otherwise it is `max_threads`, but no more than there are partitions.

`measure_sync.py` reads in the consumer group `<consumer_group_id>_memtest_<TIME>`, or in one that OLake names
when the config has none. A cluster with ACLs has to allow that group. It stays in Kafka without members until its offsets
expire.

## S3

- `rows=<ROWS_OF_THE_SYNC>,sample=<FILE>` with 500 rows from the start and 500 from the end of one file (`.csv` with its header, or one
  JSON row per line). For JSON and XML add `cols=2`, unless normalization is on.
- A file over 2 GB is read by one thread as a whole: give the rows of the largest one as `file_rows`.
- `.gz` and Parquet files: `stored` is the size of the files divided by their rows. OLake gives a thread
  2 GB of files, however large the rows in them are.
- Parquet files: `row_group` is the number of rows in the largest row group, which OLake decodes in one piece. A
  `parquet` block in `source.json` without `streaming_enabled: true` reads whole files into memory: give the rows of the
  largest file.

## Changes per run (CDC and incremental)

Ask how many rows change between two syncs. For a sync that has not run for a while, count everything since the last
run: the first run after a pause decides the memory.

## Partitioned tables

Give the user the queries for everything in the `not measured:` line together. The `chunk_partitions` query reads about
0.5 GB of a table, all of a smaller one: minutes, not seconds. Of one over 50 GB it reads 1%, 100 GB of 10 TB: run that on a
replica. A filter of the sync goes as `WHERE` into
those that read the table, not into the one that reads statistics.

`partitions`: for a time column the years, months or days from the first to the last value, both counted. For other columns ask how
many different values there are. Two columns: multiply.

```sql
SELECT MIN(<PARTITION_COLUMN>), MAX(<PARTITION_COLUMN>) FROM <SCHEMA>.<TABLE>;   -- full scan without an index on the column
```

`wide`: the columns with more than 5,000 different values, `texts`: those of them that are text or UUID, `nulls`: the
average share of NULL in the `wide` columns. An empty result means no statistics: let the user write them, or leave all out.

```sql
-- Postgres, reads the statistics that ANALYZE writes
SELECT nullif(count(*), 0) AS wide, sum((typcategory NOT IN ('N', 'D', 'B'))::int) AS texts,
       floor(100 * avg(null_frac)) / 100 AS nulls
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_attribute a ON a.attrelid = c.oid
  JOIN pg_type t ON t.oid = a.atttypid
  JOIN pg_stats s ON s.schemaname = nspname AND s.tablename = relname AND s.attname = a.attname AND inherited = (relkind = 'p')
WHERE c.oid = '<SCHEMA>.<TABLE>'::regclass AND null_frac < 1 AND (n_distinct <= 0 OR n_distinct > 5000);

-- Oracle, reads statistics
SELECT NULLIF(COUNT(*), 0) AS wide, SUM(CASE WHEN data_type LIKE '%CHAR%' OR data_type = 'RAW' THEN 1 ELSE 0 END) AS texts,
       FLOOR(100 * AVG(num_nulls / num_rows)) / 100 AS nulls
FROM all_tab_columns JOIN all_tables USING (owner, table_name)
WHERE owner = '<SCHEMA>' AND table_name = '<TABLE>' AND num_distinct > 5000;

-- DB2, reads the statistics that RUNSTATS writes
SELECT NULLIF(COUNT(*), 0) AS wide,
       SUM(CASE WHEN c.TYPENAME LIKE '%CHAR%' OR c.TYPENAME LIKE '%GRAPHIC' THEN 1 ELSE 0 END) AS texts,
       FLOOR(100 * AVG(DOUBLE(c.NUMNULLS) / t.CARD)) / 100 AS nulls
FROM SYSCAT.COLUMNS c JOIN SYSCAT.TABLES t ON t.TABSCHEMA = c.TABSCHEMA AND t.TABNAME = c.TABNAME
WHERE c.TABSCHEMA = '<SCHEMA>' AND c.TABNAME = '<TABLE>' AND c.COLCARD > 5000;

-- MySQL, and SQL Server with TOP in place of LIMIT. Every column of the table, large texts left out. The second number of a
-- column divided by the first number of the row is its share of filled rows, the rest is NULL.
SELECT COUNT(*), COUNT(DISTINCT <COLUMN_1>), COUNT(<COLUMN_1>), COUNT(DISTINCT <COLUMN_2>), COUNT(<COLUMN_2>)
FROM (SELECT <COLUMNS> FROM <TABLE> LIMIT 1000000) t;
```

Column names not known: let the user save 1,000 random rows as a .csv with a header, `sample=<FILE>` counts them. MySQL:
`SELECT * FROM <TABLE> WHERE RAND() * <ROWS_OF_THE_TABLE> < 1000`, a full scan; SQL Server in its own words. Not the
first 1,000 rows: with many lines per order, which stand together there, its columns would not count. Do not give a query that
builds the one above: MySQL cuts its text at 1,024 characters and loses columns. Give the file to the script and do not
print it, it can hold personal data.

MongoDB, Kafka and S3 with normalization on: `sample=<FILE>` with 1,000 rows counts them. Without it `cols=2` is enough.

`chunk_partitions`, only for a full load: a thread reads 2 GB of the table in one piece, and a table that grows with time
holds only a few days or months in them. The Postgres query counts them for the `<THREADS>` pieces that hold the most, as
`794/203`: give the script exactly that. A single number stands for all pieces. `<PARTITION_VALUE>` is what the partition
regex makes of a row, for example `date_trunc('day', created_at)`. For two columns it is
`(date_trunc('day', created_at), region)` in Postgres, `CONCAT(DATE(created_at), '|', region)` elsewhere.

```sql
-- Postgres, reads about 0.5 GB of the table, or 1% of one over 50 GB. A value found once stands for one that the sample missed.
SELECT string_agg(n::text, '/') AS chunk_partitions FROM (
  SELECT count(*) + count(*) FILTER (WHERE sampled = 1) AS n FROM (
    SELECT (ctid::text::point)[0]::bigint / 262144 AS chunk, <PARTITION_VALUE> AS value, count(*) AS sampled
    FROM <SCHEMA>.<TABLE> TABLESAMPLE SYSTEM (
      (SELECT greatest(1, least(100, 5e10 / sum(pg_table_size(oid)))) FROM pg_class
       WHERE oid = '<SCHEMA>.<TABLE>'::regclass OR oid IN (SELECT relid FROM pg_partition_tree('<SCHEMA>.<TABLE>'))))
    GROUP BY 1, 2) v GROUP BY chunk ORDER BY n DESC LIMIT <THREADS>) c;

-- MySQL, SQL Server, DB2, in their own words for LIMIT and DATE. <ROWS>: the rows of a chunk in the `read:` line of the script.
-- Run it a second time with every key column DESC, and take the larger number.
SELECT COUNT(DISTINCT <PARTITION_VALUE>)
FROM (SELECT <PARTITION_COLUMNS> FROM <TABLE> ORDER BY <KEY_COLUMNS> LIMIT <ROWS>) chunk;
```

- SQL Server and DB2: write the key columns in alphabetical order. OLake cuts its chunks that way.
- MongoDB is read by `_id` and S3 by file name: count the values in the first `<ROWS>` rows in that order.
- Oracle, a table without a primary key (except in Postgres), or not sure: leave it out and say that the limit is for rows
  in any order.
