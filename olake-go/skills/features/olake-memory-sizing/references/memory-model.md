# What uses the memory

Read this when an estimate looks wrong. The formulas are in `scripts/estimate_memory.py`; this page says what each part stands for. To change them, follow "Memory estimates" in the README of https://github.com/datazip-inc/ai-skills.

## Releases

`TESTED` in the script holds the releases whose syncs stayed under the limits, the newest first, with the sizes they have different from `PROFILE`. For any other release the script reads its code and compares it with the newest tested one:

- The fixed sizes below (`SIZES_IN_CODE`): a release with larger batches or files gets a higher limit at once.
- The memory that its own tests allow (`TestPostgresMemory`, `TestMongodbMemory`). OLake's CI fails when a change makes a sync hold more, until the number in the test is raised. The script multiplies the need by the largest increase (`growth`), prints all estimates and offers the test. A decrease changes nothing until somebody measures.
- The changed lines in the code a sync of this source and writer runs, from GitHub's compare, without comments, imports and the sizes above. The script prints them, and the agent says with `--extra-copies` how many more copies of a batch they keep. The script counts those in Go and, for the legacy writer, in Java too. No changed lines, or no more copies: nothing is added.

Everything that nobody could judge is `NOT CHECKED`: lines that may need memory in another way, more than `READABLE` of them, code that cannot be read or was moved, or memory tests with other sizes or threads. The limit then gets a quarter (`UNSEEN`) on top, with all estimates and the offer of the test. A size that cannot be read is that of the nearest tested release.

That quarter is there because the tests of OLake fail when Go needs 20% more, but the whole container only at its limit, up to 1.67 times the peak, and they run one table with 2 threads. So new memory of the JVM, or of many tables, threads or partitions, can pass them. `scripts/measure_sync.py` sees it: it runs the sync and gives 1.2 times the measured peak and 0.5 GB, because peaks of the same sync differed by up to 19%. Before v1.2.7 there were no memory tests. Before v0.9.1 a batch had no limit in bytes, and before v0.8.0 every chunk started a Java process of its own: the script gives no estimate for them.

## Fixed sizes

- A writer thread collects `batch_rows` rows or `batch_mb` MB, whichever comes first, and holds one batch filling and one being written.
- A backfill is cut into chunks of about `chunk_mb` MB as the source stores the rows, and one thread works on one chunk. Compressed data and LOBs that the source does not count make the rows of a chunk much larger. A MongoDB collection with ObjectIds as `_id` is cut into 4 GB of documents, or 2 million of them when they are small, others like the tables: the script counts both and takes the worse.
- A data file is closed at `arrow_file_mb` or `parquet_file_mb` MB. The arrow writer checks that after each batch, so a batch of 1 GB makes a file of 1 GB.

## Parts, per thread

| Part | Legacy writer (Java) | Arrow writer (Go) | Parquet (Go) |
| --- | --- | --- | --- |
| Batches | 2 in Go, up to 3 in Java | 3, one of them as Arrow record | 2 |
| Open files | One row group (128 MB, more until its compression is known) per partition | The whole compressed file per partition, in a buffer that doubles when it is full: 1.5 x its size, and once more for the file that is sent, see Upload. On top the open page of each column: 5 MB or 7 x the part of a batch that one file gets, at most 2.7 x its rows, both uncompressed | The whole compressed file per partition |
| New values (`wide`) | 60 bytes per value, 170 for a text, in the first 20,000 rows of a file. After them a file that got its last row lets go of the numbers and keeps the texts (341 files of 30,000 rows needed 22 MB each). The text itself is there uncompressed until 20,000 rows or 1 MB per column. Values that come back on a few rows (order ids, seconds), taken as nearly half of `wide` or 15% of all columns, whichever is more, and texts from a list (ids of another table) are remembered until they fill 2 MB: up to 20 MB per column and file | A hash table per column and file, four times as large whenever it is half full, until the column has 2 MB of different values. A number column takes 6 MB from 33,000 values in a file and 25 MB from 131,000 to 262,000, a text less, and the text itself twice. Then the table goes away. A file that got its last row keeps what it has until the chunk ends, so files of 131,000 to 262,000 rows are the worst. Columns that are mostly NULL (`nulls`) get there with more rows, but all of them | 18 bytes per value, also when it is NULL, for the first 16,000 rows of a file |
| Values that come back | | 5 to 9 bytes per row, column and file, until 2 million rows | |
| Many small open files | 1.2 MB per file and 20 KB per column in it | 32 KB per column and file | 0.5 MB per file, 20 KB per column in it, or the 18 bytes per value above when that is more, and raw rows until a column has a page of 250 KB in a file |
| Large values | The size of a row group is checked every `check_rows` rows (10, before v1.3.2 up to 100): 4 x the bytes of up to `check_rows` rows over 1 MB | Part of the open page above: rows from 8 KB fill a batch of 64 MB, 7 x that | Every page (250 KB, or one value) keeps its smallest and largest value until the end of the chunk or run: 1.7% of the rows at 1 KB per row, 1.4 x at 100 KB, 4.2 x from 250 KB, 9 x over 32 MB |
| Upload | | Java copies the file: 6 x its size, 60% of that for every further one at the same moment. How many: see below | |

What follows from it:

- A ratio that nobody measured counts as 0.4 (tables like those of users had 0.14 to 0.54), for Kafka and MongoDB without the 14 bytes of each field name, which no column holds, and for the legacy writer as 0.2 too, whichever needs more: a row group of rows that compress well holds more of them, and more values to remember.
- `wide` is not a number of columns. A column with 3,000 different values brings one with every third row in a file of 10,000 rows and with every thirtieth in one of 100,000, so the script takes the number between those two that fits the rows of a file.
- A file of sample rows gives this for each column by itself (`Column`), which the arrow writer needs: 120 columns that are mostly empty and hold few different values take little, their average looks like 100 columns of ids. The legacy writer counts with the sums, because random rows cannot show that the lines of an order stand together.
- Partitions multiply open files. A table with many columns in many partitions is the worst case of the arrow writer.
- `at_once` decides how many files grow at the same moment. Rows in the order of time fill one day or month after the other (counted twice: a few rows come late), rows of customers fill all files together. The other files are complete and only wait for the end of the chunk. In the order of time a whole batch goes to one file, which makes the open pages of wide rows large. Not known: the worse of 1 and all.
- Uploads at the same moment with the arrow writer, in Go and in Java: every open writer whose rows fill a file of `arrow_file_mb`, so one Kafka reader of four topics, or one CDC thread of four tables, can have four. A file that is not full is sent when its writer closes, and a table closes one writer at a time.
- A Kafka partition is read by one thread. A topic has no more writers than partitions, and those can all fill a file. Keys do not spread evenly: one reader counts twice its share.
- Rows over 100 KB need about twice as much with the arrow writer and in Parquet as with the legacy writer.
- Threads multiply everything above. Each further one counts 0.9, because threads need their most at different moments. The tables that one CDC thread keeps open count in full.
- More rows change nothing once every thread has a full chunk. The exceptions are Kafka and CDC to Parquet, where the smallest and largest values add up over the whole run, and changed rows.

## Changed rows (CDC and incremental)

OLake remembers every changed key until the commit at the end of the run: 260 bytes in Java for `eq` with the legacy writer (1.7 times that with `files_on_s3=no`: each key can then hold a copy of the file path), 140 bytes in Go otherwise. A key that changes again is there once, in each partition. With `pos` and `dv` the rows of a backfill are remembered too, per chunk, and every table keeps a row index open for the whole sync, up to 200 MB. Append mode remembers nothing.

A backfill and incremental runs use at most `max_threads` writers. Postgres and MySQL CDC read all their tables on one thread and keep a writer open for each, so those tables add up; tables with another sync mode run beside it on the other threads. Kafka readers each keep one writer per topic.

## Sources

Most readers hold one or two rows. The exceptions:

| Source | Extra memory per thread |
| --- | --- |
| Oracle | One fetch reads up to 128 KB of declared column width, and a LOB counts as 86 bytes of it but is read in full: often 700 rows with their LOBs |
| MySQL | About 2.5 times the largest row, when it is over 1 MB. CDC reads up to 10,240 events of 8 KB (or one row) ahead when the destination is slower, once per sync: 0.4 GB with 330-byte rows, at most 0.5 GB measured with large ones |
| S3 Parquet files | The largest row group, decoded |
| MongoDB | The decoded documents of one batch |
| Kafka | 40 MB of fetch buffers, and 0.3 GB once, whatever the number of topics |
| SQL Server | Tables without a primary key (`primary_key=no`): 8 bytes for every page of 8 KB, for all such tables together, and twice that while the lists grow. With more than one table also beside the chunks of the others |
| Postgres CDC | `preserve_toast_values: true` with the arrow writer: Java reads the old values back from four files at the same moment, 5.5 GB. Once per sync |

## From live memory to the limit

- Go lets the heap double before it collects: resident memory is about 2.25 times the live data.
- The JVM heap may grow to 75% of the container limit, and in a long sync it does. The other 25% has to hold Go and the memory of the JVM outside its heap (0.2 GB, 4.5% of the heap and a batch), or the growing heap ends in a kill. This decides the limit of small syncs with the legacy writer, and is why their peak can be well under the limit in a short run.
- The limit adds 15% (Go, arrow and Parquet) or 30% (Java heap of the legacy writer) to the computed need.
- Partitions: nobody knows how the rows of a chunk spread over them, so the script takes the largest need of a chunk in 1, 2, 4 ... or all partitions. For a backfill the list ends at `chunk_partitions`: chunks that it does not name share the partitions that are left. Not measured: from `at_once`, for a table that grew from nothing. Its first months are small, so the first of 70 chunks holds an eighth of the partitions, and the fourth a thirtieth. Fewer partitions with more rows each can need more, so chunks from three `PLACES` of the table count, but only those that are open together. Changes can always hit all.
- Chunks: a table of 1.2 chunks is one full chunk and a small rest, not two full ones. The user often knows only the bytes of the values, so the script also counts the chunks with a tenth of each page free and 30 bytes for the header of a row (`ROW_ON_DISK`): 60 bytes in Postgres take 92 on disk.
