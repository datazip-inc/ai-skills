#!/usr/bin/env python3
"""Estimate the container memory limit one OLake sync needs. Python 3.9 or newer, standard library only.

  python3 estimate_memory.py --source postgres --destination iceberg --threads 4 \\
      --stream "name=orders,rows=120M,avg=850,max=20K,cols=18,partitions=36,sync_mode=cdc,state=yes,changes=2M"

Repeat --stream for every selected table. Only rows and avg (or sample) are required:
  rows         rows one sync reads, after a filter if there is one
  avg, max     bytes of the average and of the largest row (max: 4 x avg)
  stored       bytes per row as the source stores them: compressed, without the LOBs of oracle and db2 (avg, or an error where it is needed)
  big          rows over 1 MB (100, or fewer when avg and max leave no room for them)
  cols         columns in the destination (20); 2 when normalization is off
  wide         columns with many different values, also when one stays for a few rows (70% of cols)
  texts        those of them that hold text or a UUID, not numbers or dates (half of cols, fewer when avg is small)
  nulls        average share of NULL in the wide columns, 0.9 when they are filled in every tenth row (0)
  partitions   different partition values in the table (1)
  chunk_partitions  different partition values in 2 GB of the table as OLake reads it: the most, or those of the --threads
               pieces that hold the most, as 794/203 (partitions)
  ratio        compressed size / source size in the destination (0.5; Iceberg legacy writer: 0.2 or 0.5, whichever needs more)
  sync_mode    full_refresh, incremental, cdc or strict_cdc (full_refresh; strict_cdc for kafka)
  state        yes when an earlier run finished the backfill of this table (no)
  primary_key  SQL Server: no when the table has none (yes)
  preserve_toast_values  Postgres CDC: yes when source.json sets it (no)
  changes      changed rows that one run reads, unless sync_mode is full_refresh (1% of rows; all rows for kafka)
  update_type  eq, pos, dv, or append (eq; append for kafka and s3)
  topic_partitions  Kafka: partitions of the topic, which limit how many threads read it (--threads)
  row_group    S3: rows in the largest row group of the Parquet files (0)
  file_rows    S3: rows in the largest file, when it is over 2 GB (0)
  sample       a .csv file with a header, or a file with one JSON row per line: fills avg, max, cols, wide, texts, nulls and ratio
Numbers take K, M, G. What each part of the formula stands for: references/memory-model.md
"""
import argparse, csv, functools, http.client, json, math, re, sys, urllib.error, urllib.request, zlib

MB, GB = 1 << 20, 1e9  # OLake's own sizes are in MB of 1024 x 1024 bytes. The limit is in decimal GB: Docker's m gives 5% more
RELEASES = "https://github.com/datazip-inc/olake-go/releases/latest"
CODE = "https://raw.githubusercontent.com/datazip-inc/olake-go/{}/{}"
COMPARE = "https://api.github.com/repos/datazip-inc/olake-go/compare/{}...{}"
# Releases whose syncs stayed under these limits, the newest first, and the sizes they have different from PROFILE
TESTED = {"v1.3.2": {}, "v1.3.1": {"batch_mb": 1024, "check_rows": 100}, "v1.3.0": {"batch_mb": 1024, "check_rows": 100}}
NEWEST = next(iter(TESTED))  # any other release is compared with this one
UNSEEN = 1.2  # room for memory that OLake's own tests do not notice, see "Releases" in references/memory-model.md
FEW_LINES = 20  # up to so many changed lines, without a changed number, that room is enough and one limit is the whole answer
# The sizes the formulas work with. growth: the memory of a release compared with NEWEST
PROFILE = {"batch_rows": 10000, "batch_mb": 64, "chunk_mb": 2048, "arrow_file_mb": 512, "parquet_file_mb": 512, "check_rows": 10, "growth": 1}
ICEBERG_JAVA = "destination/iceberg/olake-iceberg-java-writer/src/main/"
# Where a release has them in its code: the file, what stands before the number, and the bytes of a unit
SIZES_IN_CODE = {
    "batch_rows": ("protocol/root.go", r'"destination-buffer-size", "", ', 1),
    "batch_mb": ("constants/constants.go", r"MaxDestinationBatchBytes = SizeFromEnv\(\w+, ", MB),
    "chunk_mb": ("constants/constants.go", r"EffectiveParquetSize = SizeFromEnv\(\w+, ", MB),
    "arrow_file_mb": ("destination/iceberg/arrow-writer/utils.go", r"targetDataFileSize\s+= constants.SizeFromEnv\([\w.]+, ", MB),
    "parquet_file_mb": ("destination/parquet/config.go", r"defaultMaxFileSizeMB\s+= ", 1),
    "check_rows": (ICEBERG_JAVA + "java/io/olake/iceberg/IcebergUtil.java", r'row-group-check-max-record-count", "', 1)}
# The memory OLake's CI allows its test syncs: a change that uses more fails until somebody raises these numbers
MEMORY_TESTS = ("tests/postgres/postgres_test.go", "tests/mongodb/mongodb_test.go")
TEST_SIZES = "tests/testutils/memory/memory.go"  # the batch and file sizes and the threads those syncs run with
SOURCES = ("postgres", "mysql", "mongodb", "oracle", "mssql", "db2", "s3", "kafka")
SYNC_MODES = ("full_refresh", "incremental", "cdc", "strict_cdc")
UPDATE_TYPES = ("eq", "pos", "dv", "append")
SIZES = ("avg", "max", "stored")
COUNTS = ("rows", "big", "cols", "wide", "texts", "nulls", "partitions", "chunk_partitions", "ratio", "changes", "row_group", "file_rows",
          "topic_partitions")
YES_OR_NO = {"state": "no", "primary_key": "yes", "preserve_toast_values": "no"}  # and what they are when nobody says
MAY_BE_ZERO = ("big", "wide", "texts", "nulls", "changes", "row_group", "file_rows")
ONE_WRITER_PER_STREAM = ("postgres", "mysql")  # their CDC keeps every stream's writer open, whatever max_threads is
STORED_NEEDED = {"postgres": 2048, "oracle": 4096, "db2": 4096, "mongodb": 0}  # bytes per row from which they are stored compressed or apart


NUMBER_OR_DATE = re.compile(r"-?\d*\.?\d*(e[-+]?\d+)?|\d{4}-\d\d-\d\d([ T].*)?", re.IGNORECASE)


def number(key, text):
    """850, 20K, 1.5M, 2G. A trailing B is bytes in a size (850B, 20KB) and billions in a count (2B rows)."""
    value = text.strip().upper()
    value = value.rstrip("B") if key in SIZES else value.replace("B", "G")
    unit = {"K": 1e3, "M": 1e6, "G": 1e9}.get(value[-1:], 1)
    try:
        result = float(value[:-1] if unit > 1 else value) * unit
    except ValueError:
        raise ValueError(f"{key}={text} is not a number (K, M and G are allowed, thousands separators are not)") from None
    if not (0 < result < math.inf or result == 0 and key in MAY_BE_ZERO):
        raise ValueError(f"{key}={text} has to be above 0 (no statistics yet? analyze the table first)")
    return result


def from_sample(path, source):
    """Row size, columns, how many columns hold many different values, how many of those are text and how empty they are, and how
    well the rows compress."""
    is_csv = path.endswith(".csv")
    csv.field_size_limit(1 << 30)
    try:
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f) if is_csv else map(json.loads, filter(str.strip, f)))
    except (ValueError, csv.Error) as error:
        raise ValueError(f"{path}: write one JSON row per line, or a .csv with a header ({error})") from None
    rows = [{k: v if isinstance(v, str) else json.dumps(v) for k, v in row.items() if k} for row in rows if isinstance(row, dict)]
    if not any(any(row.values()) for row in rows):
        raise ValueError(f"{path}: no rows found, write one JSON row per line, or a .csv with a header")
    columns = {}
    for row in rows:
        for key, value in row.items():
            columns.setdefault(key, []).append(value)
    count_names = source in ("kafka", "mongodb", "s3") and not is_csv  # whole JSON documents are read, field names included
    sizes = [sum(len(v.encode()) + (len(k) + 4 if count_names else 0) for k, v in row.items()) for row in rows]
    filled = [[v for v in values if v.lower() not in ("", "null")] for values in columns.values()]
    # Rows near each other share values, as the lines of an order or the events of a session do. So a column counts when its values
    # go on changing: more than half of those in the second half of the rows are not in the first
    varied = [v for v in filled if len(set(v)) > len(v) / 20 and len({*v[len(v) // 2:]} - {*v[:len(v) // 2]}) > len({*v[len(v) // 2:]}) / 2]
    raw = ["\n".join(values).encode() for values in columns.values()]
    return {"avg": sum(sizes) / len(sizes), "max": max(sizes), "cols": len(columns),
            "wide": len(varied), "texts": sum(not all(map(NUMBER_OR_DATE.fullmatch, v)) for v in varied),
            "nulls": 1 - sum(map(len, varied)) / len(rows) / len(varied) if varied else 0,
            "ratio": sum(len(zlib.compress(r, 1)) for r in raw) / sum(map(len, raw))}


def parse_stream(text, source):
    parts = [part.strip() for part in text.split(",")]
    if not all("=" in part for part in parts):
        raise ValueError("write key=value,key=value, and numbers without thousands separators")
    given = dict(part.split("=", 1) for part in parts)
    answers = {key: given.pop(key, default).lower() for key, default in YES_OR_NO.items()}
    s = {"name": given.pop("name", "table"), **{key: answer == "yes" for key, answer in answers.items()},
         "sync_mode": given.pop("sync_mode", "strict_cdc" if source == "kafka" else "full_refresh").lower(),
         "update_type": given.pop("update_type", "append" if source in ("kafka", "s3") else "eq").lower()}
    if s["sync_mode"] not in SYNC_MODES or s["update_type"] not in UPDATE_TYPES or not {"yes", "no"}.issuperset(answers.values()):
        raise ValueError(f"sync_mode is one of {SYNC_MODES}, update_type one of {UPDATE_TYPES}, {', '.join(YES_OR_NO)} yes or no")
    if "sample" in given:
        s.update(from_sample(given.pop("sample"), source))
    unknown = set(given) - set(SIZES + COUNTS)
    if unknown:
        raise ValueError(f"unknown keys {sorted(unknown)}")
    if "chunk_partitions" in given:
        s["chunk_partitions"] = sorted((number("chunk_partitions", n) for n in given.pop("chunk_partitions").split("/")), reverse=True)
    s.update({key: number(key, value) for key, value in given.items()})
    if "rows" not in s or "avg" not in s:
        raise ValueError("rows and avg (or sample) are required")
    if "chunk_partitions" in s and "partitions" not in s:
        raise ValueError("chunk_partitions needs partitions, the number in the whole table")
    if s.get("nulls", 0) >= 1:
        raise ValueError("nulls is a share from 0 to below 1")
    s["backfill"] = s["sync_mode"] == "full_refresh" or not s["state"] and s["sync_mode"] != "strict_cdc"
    if s["backfill"] and "stored" not in s and (s["avg"] > STORED_NEEDED.get(source, math.inf) or source == "s3" and "row_group" in s):
        raise ValueError("add stored=<bytes per row on disk> (oracle and db2: without LOB columns), OLake cuts chunks by it; not known: "
                         "200 for oracle and db2, else avg / 4")
    s["given"] = set(s)
    s.setdefault("stored", s["avg"])
    s["max"] = max(s.get("max", 4 * s["avg"]), s["avg"])
    s.setdefault("cols", 20)
    s["wide"] = min(s.get("wide", 0.7 * s["cols"]), s["cols"]) + 1  # _olake_id differs in every row
    s["filled"] = 1 + (s["wide"] - 1) * (1 - s.get("nulls", 0))  # wide columns that would hold the same values without a NULL
    s["texts"] = min(s.get("texts", min(s["cols"] / 2, max(0, s["avg"] - 4 * s["cols"]) / 8)), s["wide"])
    s["cols"] += 3  # _olake_id, _op_type and _olake_timestamp
    s.setdefault("ratio", 0.5)
    s.setdefault("changes", s["rows"] if source == "kafka" else 0.01 * s["rows"])
    s.setdefault("big", min(100, s["rows"] * s["avg"] / s["max"]))
    if s["max"] <= MB:
        s["big"] = 0
    s.setdefault("partitions", 1)
    s["in_table"] = s["partitions"]
    s.setdefault("row_group", 0)
    s.setdefault("file_rows", 0)
    return s


def not_measured(source, kind, threads, s):
    """Facts that decide the limit of this table and that nobody gave."""
    partitioned = s["partitions"] > 1
    many_values = partitioned and kind != "parquet" and s["cols"] > 5  # normalization off: 2 columns and those of OLake
    decides = {"wide": many_values, "texts": many_values, "row_group": source == "s3",
               # nobody can count them in Oracle, and a table of one chunk has them all in it
               "chunk_partitions": partitioned and s["backfill"] and source != "oracle" and chunk_rows(source, s) < s["rows"],
               "topic_partitions": source == "kafka" and threads > 1}
    return [key for key, matters in decides.items() if matters and key not in s["given"]]


def chunk_rows(source, s):
    """Rows of one backfill chunk: about 2 GB as the source stores them. MongoDB: up to 4 GB of documents. S3: at least one file."""
    size = PROFILE["chunk_mb"] * MB
    return min(s["rows"], max(1, size / s["stored"], 2 * size / s["avg"] if source == "mongodb" else 0, s["file_rows"]))


def chunk_partitions(s, rows):
    """Partition values in every backfill chunk, the most first: all of them, or as measured, but the first no less than its
    share of the table. Chunks that were not given hold no more than the last one that was."""
    most, *others = s.get("chunk_partitions", [s["partitions"]])
    counts = [max(most, s["partitions"] * rows / s["rows"]), *others]
    counts += counts[-1:] * (math.ceil(s["rows"] / rows) - len(counts))
    return [min(s["partitions"], count) for count in counts]


def reader(source, s, n, batch):
    """Live Go bytes of one reader, beyond the batch it fills."""
    if source == "oracle":  # one fetch brings up to 128 KB of declared width (a LOB counts as 86 bytes), with the LOBs in full, in about three copies
        return 3.2 * min(n, 131072 / (86 + 16 * max(0, s["cols"] - 4)) + 1) * s["avg"]
    if source == "mysql":
        return 2.5 * s["max"] if s["max"] > MB else 0
    if source == "s3":  # a Parquet row group is decoded in one piece
        return s["row_group"] * (s["avg"] + 24 * s["cols"])
    if source == "mongodb":  # decoded documents
        return batch
    return 0


def binlog_queue(streams):
    """MySQL CDC reads up to 10,240 events of 8 KB (or one row) ahead of a slow destination. Large rows filled at most 0.5 GB of it."""
    return max(min(0.5 * GB, min(2 * s["changes"], 10240 * max(1, 8192 / s["avg"])) * (s["avg"] + 28 * s["cols"])) for s in streams)


def page_bounds(size):
    """Every Parquet page (250 KB, or one value) keeps its smallest and largest value until the files are closed: their share of the rows."""
    return 9 if size > 32 * MB else 4.2 / math.ceil(250e3 / size)


def writer(kind, s, n, changed):
    """Live bytes of one writer that writes n rows before it closes its files: Go, Java, Java during one upload, its batch, and
    Go when it is told a cap: without what is reserved and never used."""
    avg, cols, ratio, parts = s["avg"], s["cols"], s["ratio"], min(s["partitions"], n)
    per_file = n / parts
    text = max(0, avg - 8 * (cols - s["wide"] + s["filled"]))  # bytes of long values in a row
    texts = min(s["texts"], s["filled"])  # as if they had no NULL
    batch_rows = min(n, PROFILE["batch_rows"], max(1, PROFILE["batch_mb"] * MB / avg))
    batch = max(batch_rows * avg, s["max"] if s["max"] > PROFILE["batch_mb"] * MB else 0)
    go = 2.2 * batch + 120 * batch_rows * cols + (s["max"] if s["max"] > MB else 0)
    raw = n * avg

    if kind == "parquet":
        unflushed = min(1, parts * cols * MB / 2 / raw)  # share of the rows in pages that are not full yet
        files = 1.06 * min(min(1, 1.25 * ratio) * raw, parts * PROFILE["parquet_file_mb"] * MB)
        bounds = max(page_bounds(avg) * raw, page_bounds(s["max"]) * min(raw, s["big"] * s["max"]))
        # A column of an open file has 3 to 5 buffers that start at 4 KB and double. Beside the values they hold 5 bytes for every
        # row, NULL or not, and 8 more for a text: with the doubling, 18 fits the measured files. About 16,000 rows fill its pages.
        open_files = 5e5 * parts + cols * max(20e3 * parts, 2e3 * parts + 18 * min(n, 16e3 * parts))
        go += open_files + unflushed * 1.4 * raw + (1 - unflushed) * files + bounds
        return go, 0, 0, batch, go

    index = 140 * n if s["update_type"] in ("pos", "dv") else 0
    if kind == "arrow":
        if changed and s["update_type"] == "eq":
            index = 140 * n
        written, full = batch * ratio, PROFILE["arrow_file_mb"] * MB
        # the size is checked after each batch, and a batch that ends just under it takes one more: twice the size with 1 GB batches
        file = min(full + written, max(2 * full, written), raw * ratio / parts)
        long_values = min(n * text, parts * cols / 3 * MB)  # not yet a full 1 MB page
        # A column remembers its different values in a hash table until they fill 2 MB: 262,000 numbers, or texts with 4 bytes more
        # than their length. The table grows fourfold when it is half full, up to 25 MB: 48 to 192 bytes per value. 135 was enough
        # at every step in the measured syncs, and a few rows more do not look like four times the memory.
        text_values = min(per_file, max(6e4, 2 * MB / (12 + text / max(1, texts))))
        text_columns = s["texts"] if "texts" in s["given"] else 0  # numbers need more
        dictionaries = parts * min(135 * per_file * s["filled"],
                                   (s["wide"] - text_columns) * min(135 * per_file, 25.2e6) + text_columns * min(135 * text_values, 25.2e6))
        # A page closes after a whole batch, and an open file keeps several times what it gets of one, however well it is compressed.
        # Rows in the order of the partitions go to one file: all partitions / chunks files in a chunk are of that kind. Changed
        # rows come in the order in which they were written.
        files_of_batch = 1 if changed else max(1, parts - s["in_table"] * n / s["rows"])
        pages = min(raw, GB, GB * avg / 8192)
        more = max(0, parts * min(7 * batch_rows * avg / files_of_batch, 2.7 * per_file * avg) - pages)
        # the batch is copied once more, into an Arrow record
        go += batch + index + dictionaries + 2.5 * long_values + (parts + 1.4) * file + pages + more + 32e3 * parts * cols
        return go, 0, 6 * file, batch, go - 0.43 * more

    check = PROFILE["check_rows"]  # Parquet looks at the size of its pages and row groups once in so many rows
    group = min(per_file, max(check, 128 * MB / (avg * ratio)))  # rows of an open row group
    values = min(group, 20000)  # a column remembers its different values until its first page closes, after 20,000 rows
    # text stays as it is until its page closes: after 1 MB in a column or those 20,000 rows
    open_rows = min(values, max(check, max(1, s["texts"]) * MB / max(1, text)))
    pages = parts * min(170 * MB, open_rows * text + (group - open_rows) * avg * ratio)
    unchecked = min(n, check * parts)  # rows since the last check; those over 1 MB exist raw, encoded and compressed
    pages += 4 * min(raw, min(s["big"], unchecked) * s["max"] + ((unchecked - min(s["big"], unchecked)) * avg if avg > MB else 0))
    # A dictionary of up to 2 MB stays when it saves space: for values that come back on a few rows (order ids, seconds), taken as
    # nearly half of the wide columns or 15% of all, whichever is more, and for texts that come from a list (ids of another table),
    # taken as every third text
    repeated = 150 * min(s["filled"], max(0.15 * cols, 0.45 * s["filled"])) * min(group / 4, MB / 8) + 230 * texts / 3 * max(0, min(group, 52e3) - values)
    java = 3 * batch + parts * (values * (60 * s["filled"] + 110 * texts) + repeated + 20e3 * cols + 1.2e6) + pages
    if changed and s["update_type"] == "eq":
        java += 260 * n  # every changed key is remembered until the commit
    return go + index, java, 0, batch, go + index


def need(kind, writers, threads, beside=0, overlap=1, old_values=0):
    """Expected peak and safe limit for writers = [(go, java, full, last, batch, capped)] that are open at the same moment, and for the
    live Go bytes beside them. full: Java during the upload of a full file, at any moment, last: of a file that is not full, sent
    by up to threads writers when they close. capped: go with a cap. old_values: Java, for reading old values back. go_cap and heap_cap:
    the sizes at which Go and Java can be told to clean up, off_heap: all beside those two (the JVM's own memory, batches on their
    way to Java, file pages). kind parquet: Go alone, without Java."""
    def live(sizes):
        return 0.17 * GB + beside + max(sizes) + overlap * (sum(sizes) - max(sizes))

    go = 0.05 * GB + 2.25 * live([w[0] for w in writers])  # Go frees memory when the heap has doubled
    go_cap = 0.3 * GB + 1.2 * live([w[5] for w in writers])
    disk = 0.5 * GB  # file pages on their way to a busy disk: a capped sync was killed with 0.26 GB of them
    if kind == "parquet":
        return {"go": go, "java": 0, "limit": 1.15 * go + 0.1 * GB, "go_cap": go_cap, "heap_cap": 0, "off_heap": disk}
    if kind == "arrow":
        uploads = sorted([w[2] for w in writers] + sorted((w[3] for w in writers), reverse=True)[:threads], reverse=True)
        java = 0.35 * GB + uploads[0] * 0.4 + 0.6 * sum(uploads) + old_values
        # All threads can send a file at the same moment. The JVM holds each about 2.4 times in its heap and as often beside it.
        # With four files a heap of 9 times the size of one failed at once, one of 10.7 times in one of about 12 syncs: 13 times and a bit.
        return {"go": go, "java": java, "limit": 1.15 * (go + java), "go_cap": go_cap,
                "heap_cap": 0.5 * GB + 0.55 * sum(uploads) + old_values, "off_heap": disk + 0.4 * GB + 0.4 * sum(uploads)}
    java = 0.1 * GB + sum(w[1] for w in writers)
    busy = min(threads, len(writers))
    outside_heap = go + 0.17 * GB + 0.04 * GB * busy + sum(w[4] for w in writers)  # a batch of each writer is on its way to Java
    # The JVM may grow its heap to 75% of the limit, so the other 25% should hold Go and the JVM's own memory, which grows
    # with the heap (4.5% of it): 1 / (0.25 - 0.045 * 0.75) = 4.6.
    # When those are large, room for the heap the JVM really grows to is enough.
    spare = min(1.7 * java, 3 * GB) + (2 + 0.5 * busy) * GB
    room = min(4.6 * outside_heap, 1.15 * outside_heap + 1.3 * java + spare)
    limit = max(room, 1.3 * java / 0.75)
    # without a cap the JVM lets the heap grow before it cleans up
    return {"go": go, "java": min(java + 1.5 * GB, 0.75 * limit), "limit": limit,
            "go_cap": go_cap, "heap_cap": 0.5 * GB + 1.3 * java, "off_heap": disk + outside_heap - go}


def estimate(source, kind, threads, streams):
    """{phase of the sync: result of need()}"""
    def open_writer(s, rows, changed=False):
        go, java, upload, batch, capped = writer(kind, s, max(1, rows), changed)
        fills = rows * s["avg"] * s["ratio"] > 0.75 * PROFILE["arrow_file_mb"] * MB  # a sample gives the ratio a quarter too small
        read = reader(source, s, rows, batch)
        return go + read, java, upload * fills, upload * (not fills), batch, capped + read

    def of_one_table(writers):
        """A table closes one writer at a time, so only one of them sends its last file."""
        return writers[:1] + [(go, java, full, 0, *rest) for go, java, full, _, *rest in writers[1:]]

    def of_one_topic(s):
        """A Kafka partition is read by one reader, so a few of them can get most rows of a topic: as many files as the topic
        fills can be full at the same moment, or all of a small one is one last file. In Go an even share for all readers is
        the most."""
        readers = min(threads, math.ceil(s.get("topic_partitions", threads)))
        full, last = open_writer(s, s["changes"], True)[2:4]
        files = s["changes"] * s["avg"] * s["ratio"] // (0.75 * PROFILE["arrow_file_mb"] * MB)
        writers = of_one_table([open_writer(s, s["changes"] / readers, True)] * readers)
        return [(go, java, full if i < files else 0, share if i else max(share, last), *rest)
                for i, (go, java, _, share, *rest) in enumerate(writers)]

    # pos and dv open a row index for every table when the sync starts
    indexes = sum(0.2 * GB if source == "kafka" else min(90 * s["rows"], 0.2 * GB)
                  for s in streams if kind != "parquet" and s["update_type"] in ("pos", "dv"))
    if source == "kafka":  # no backfill: every reader has 150 MB of fetch buffers and keeps a writer open for every topic
        writers = [w for s in streams for w in of_one_topic(s)]
        closing = threads * min(threads, len(streams))  # at the end every reader closes up to max_threads writers at once
        return {"topic read": need(kind, writers, closing if kind == "arrow" else threads, indexes + 0.15 * GB * threads)}

    def largest(writers, count):
        """count writers with the most Go, Java, upload and batch bytes found in any of them: safe for every choice of writers."""
        return list(zip(*(sorted(part, reverse=True)[:count] for part in zip(*writers))))

    in_turn, beside_cdc, shared = [], [], []  # shared: the writers one CDC thread keeps open together
    for s in streams:
        one_cdc_thread = source in ONE_WRITER_PER_STREAM and "cdc" in s["sync_mode"]
        writers = []
        if s["backfill"]:
            rows = chunk_rows(source, s)
            writers += of_one_table([open_writer({**s, "partitions": count}, rows) for count in chunk_partitions(s, rows)[:threads]])
        if s["sync_mode"] != "full_refresh":
            (shared if one_cdc_thread else writers).append(open_writer(s, s["changes"], True))
        in_turn += writers
        if not one_cdc_thread:  # CDC starts when the backfills of its tables are done
            beside_cdc += writers
    phases = {}
    # To cut the chunks of a table without a primary key OLake lists all its pages of 8 KB: 8 bytes each, twice whenever the list
    # grows. It does so for all tables at the same moment, and beside the chunks of those that are ready.
    page_lists = sum(8 * s["rows"] * s["stored"] / 8192 for s in streams if source == "mssql" and s["backfill"] and not s["primary_key"])
    if page_lists:
        phases["chunk planning"] = need("parquet", [(page_lists, 0, 0, 0, 0, 2 * page_lists)], 1)
    if in_turn:
        # Without partitions an arrow file closes at 512 MB, and threads get there at different moments: 4 threads held 2.8 times one.
        overlap = 0.8 if kind == "arrow" and all(s["partitions"] == 1 and s["sync_mode"] == "full_refresh" for s in streams) else 1
        beside = indexes + (page_lists if len(streams) > 1 else 0)
        phases["backfill" if any(s["backfill"] for s in streams) else "change read"] = need(kind, largest(in_turn, threads), threads, beside, overlap)
    if shared:
        queue = binlog_queue([s for s in streams if "cdc" in s["sync_mode"]]) if source == "mysql" else 0
        # Java reads the old values of unchanged large columns from four files at the same moment
        old_values = 5.5 * GB if source == "postgres" and any(s["preserve_toast_values"] for s in streams) else 0
        phases["CDC read"] = need(kind, shared + largest(beside_cdc, threads - 1), threads, indexes + queue, old_values=old_values)
    return phases


def in_steps(size, least=0.0):
    """Bytes as GB, the next half up."""
    return max(least, math.ceil(size / GB * 2) / 2)


def with_caps(result):
    """The limit in GB when Go and Java are told their caps."""
    return min(in_steps(result["limit"], 2), in_steps(result["capped"], 1))


def shrunk(streams):
    """The tables when their rows shrink to a fifth, as logs and JSON often do, unless the ratio was measured."""
    return [s if "ratio" in s["given"] else {**s, "ratio": 0.2} for s in streams]


def parts(source, kind, threads, streams):
    """What the backfills and the changes of a sync need when each is alone: two results of limit(). None when it has only one of them."""
    reads = [{**s, "backfill": False} for s in streams if s["sync_mode"] != "full_refresh"]
    if source == "kafka" or not reads or not any(s["backfill"] for s in streams):
        return None
    backfills = [{**s, "changes": 1, "preserve_toast_values": False} for s in streams]
    return limit(source, kind, threads, backfills), limit(source, kind, threads, reads)


def limit(source, kind, threads, streams):
    """(limit in GB, phase that needs it, result of need()) for the worst case: the rows of a chunk in 1, 2, 4 ... or all
    partitions of a table, and all threads on one table or on the largest of all tables."""
    def size(phase):
        return phase[1]["limit"], phase[1]["go"] + phase[1]["java"]

    def worst_phase(tables):
        return max(estimate(source, kind, threads, tables).items(), key=size)

    powers = range(int(max(s["partitions"] for s in streams)).bit_length() + 1)
    spreads = [[{**s, "partitions": min(s["partitions"], 2 ** power)} for s in streams] for power in powers]
    # rows in the order of the partitions: a chunk holds its share of them
    spreads.append([{**s, "partitions": math.ceil(s["partitions"] * chunk_rows(source, s) / s["rows"])} for s in streams])
    if kind == "legacy":  # the better they compress, the more rows one row group holds, with all their different values
        spreads = [*spreads, *map(shrunk, spreads)]
    worst = [max(tables, key=lambda table: worst_phase([table])[1]["limit"]) for tables in zip(*spreads)]
    phases = [phase for tables in [*spreads, worst] for phase in estimate(source, kind, threads, tables).items()]
    name, result = max(phases, key=size)
    result = {**result, **max(({part: phase[part] for part in ("go", "java")} for _, phase in phases), key=lambda peak: peak["go"] + peak["java"])}
    result.update({part: max(phase[part] for _, phase in phases) for part in ("go_cap", "heap_cap", "off_heap")})
    result = {part: value * PROFILE["growth"] for part, value in result.items()}
    result["capped"] = 1.05 * (result["go_cap"] + 1.045 * result["heap_cap"] + result["off_heap"])
    return in_steps(result["limit"], 2), name, result


@functools.cache
def code(release, path):
    with urllib.request.urlopen(CODE.format(release, path), timeout=10) as response:
        return response.read().decode()


def size_in_code(release, key):
    """10000, int64(64)*1024*1024 or int64(512*1024*1024), in the unit of PROFILE. Written in any other way it is an error, not a guess."""
    path, before, unit = SIZES_IN_CODE[key]
    value = re.search(before + r"""((?:int64|[\d()* ])+)(?=[,/"\n])""", code(release, path))
    if not value:
        raise ValueError(f"{key} is not in {path} as before")
    return math.prod(map(int, re.findall(r"\d+", value[1].replace("int64", "")))) / unit


def memory_tests(release):
    """{(file, case, field): MB} of the memory tests of a release."""
    allowed, case = {}, ""
    for path in MEMORY_TESTS:
        for name, field, value in re.findall(r'"(\w+)": \{|(\w+MiB): +(\d+)', code(release, path)):
            if name:
                case = name
            else:
                allowed[path, case, field] = int(value)
    return allowed


def growth(release, kind, same_batch):
    """How much more memory the tests of a release allow this writer than those of NEWEST, at least 1."""
    if len({tuple(re.findall(r'"OLAKE_TEST_\w+": +\d+|maxThreads += \d+', code(tag, TEST_SIZES))) for tag in (release, NEWEST)}) > 1:
        raise ValueError(f"its memory tests run with other sizes than those of {NEWEST}")
    now, newest = memory_tests(release), memory_tests(NEWEST)
    ratios = {key: now[key] / newest[key] for key in now.keys() & newest.keys()}
    if not same_batch:  # rows of 64 KB fill a batch of any size, and the formulas count that already
        ratios = {key: ratio for key, ratio in ratios.items() if not re.search("toast|large|bigdocs", key[1])}
    own = [ratio for key, ratio in ratios.items() if key[1].startswith(kind)]
    if kind == "parquet":  # had no test in v1.3.2, but shares its reader and its batches with the legacy writer
        own = own or [ratio for key, ratio in ratios.items() if key[1].startswith("legacy")]
    if not own:
        raise ValueError(f"no memory tests of the {kind} writer to compare with")
    return max(1, *own)


def changed_lines(release, source, kind):
    """(lines that differ from NEWEST in the code a sync of this source and writer runs, does one of them hold a new number:
    a size of a buffer, a cache or a file is one line)"""
    others = "|".join(other for other in SOURCES if other != source)
    writers = {"parquet": "iceberg", "arrow": "parquet|iceberg/legacy-writer", "legacy": "parquet|iceberg/arrow-writer"}[kind]
    not_used = re.compile(rf"(drivers|pkg)/({others})/|destination/({writers})/|(.*/)?(tests?|testutils)/|.*_test\.go")
    # a new version of the libraries that write the files counts, any other dependency does not
    library = re.compile(r"^[+-].*(parquet|arrow|iceberg).*\d", re.MULTILINE)
    with urllib.request.urlopen(COMPARE.format(NEWEST, release), timeout=10) as response:
        diff = json.load(response)
    if diff["status"] == "behind" or len(diff["files"]) >= 300:  # GitHub lists no files for an older release, and never more than 300
        raise ValueError("an older release, or 300 changed files and more")
    files = [file for file in diff["files"] if file["filename"].endswith((".go", ".java")) and not not_used.match(file["filename"])
             or re.fullmatch(r"go\.mod|.*/pom\.xml", file["filename"]) and library.search(file.get("patch", ""))]
    return sum(file["changes"] for file in files), any(re.search(r"^\+.*(\b\d{2}|\d\)? *(\*|<<)|\* *\d)", file.get("patch", ""), re.MULTILINE) for file in files)


def load_profile(release, source, kind):
    """What is known about a release: (the line that says what the limit is based on, its sizes and growth, how much more memory
    it may need than that, whether that is worth a test)."""
    release = "v" + release if release[:1].isdigit() else release
    newest, sizes, problem = {**PROFILE, **TESTED[NEWEST]}, {}, None
    numbers = [int(part) for part in re.findall(r"\d+", release)]
    if numbers and release.startswith("v") and numbers < [0, 9, 1]:
        sys.exit(f"{release}: before v0.9.1 OLake starts Java in another way and has no limit for a batch, so there is no estimate. Upgrade first.")
    try:
        if release == "latest":
            with urllib.request.urlopen(RELEASES, timeout=10) as response:
                release = response.geturl().rsplit("/", 1)[-1]
        if release in TESTED:
            return f"{release}, tested", TESTED[release], 1, False
        for key in SIZES_IN_CODE:
            try:
                sizes[key] = size_in_code(release, key)
            except (urllib.error.HTTPError, ValueError) as error:  # moved or renamed: the others still count
                problem = error
        sizes["growth"] = growth(release, kind, sizes.get("batch_mb", newest["batch_mb"]) == newest["batch_mb"])
    except (OSError, ValueError, http.client.HTTPException) as error:
        problem = error
    if problem:
        like = [*TESTED][-1] if numbers and numbers < [int(part) for part in re.findall(r"\d+", NEWEST)] else NEWEST
        nearest = {**PROFILE, **TESTED[like]}
        sizes = {**nearest, **{key: max(nearest[key], size) for key, size in sizes.items()}}
        return f"{release}, NOT CHECKED against its code ({problem}): at least the need of {like}, and a quarter more", sizes, 1.25, True
    based_on = f"{release}, not tested: the sizes in its code and {sizes['growth']:.2f} x the memory of {NEWEST}, as in its tests"
    try:
        lines, new_number = changed_lines(release, source, kind)
    except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
        return f"{based_on}; its changes are not known ({error})", sizes, UNSEEN, True
    return f"{based_on}; {lines or 'no'} changed lines in the code this sync runs", sizes, UNSEEN if lines else 1, lines > FEW_LINES or new_number or sizes["growth"] > 1


def minutes_to_test(source, threads, streams):
    """(least, most) minutes of measure_sync.py: until all threads were on every table once at 90 MB/s, and the whole sync at
    10 MB/s, the speeds of the measured syncs. Kafka is always read to the end."""
    first = sum((s["rows"] if source == "kafka" else min(s["rows"], threads * chunk_rows(source, s))) * s["avg"] for s in streams)
    whole = sum(s["rows"] * s["avg"] for s in streams)
    return [math.ceil(size / speed / 60) + 1 for size, speed in ((first, 90e6), (whole, 10e6))]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, choices=SOURCES)
    parser.add_argument("--destination", required=True, choices=["iceberg", "parquet"])
    parser.add_argument("--arrow", action="store_true", help="iceberg with arrow_writes: true")
    parser.add_argument("--threads", type=int, default=1, help="max_threads of the source config (1)")
    parser.add_argument("--release", default="latest", help="OLake release, for example v1.4.0 (latest)")
    parser.add_argument("--max-file-size-mb", type=float, help="max_file_size_mb of a Parquet destination, when set")
    parser.add_argument("--destination-buffer-size", type=int, help="the sync flag of the same name, when set")
    parser.add_argument("--stream", action="append", required=True, metavar="KEY=VALUE,...", help="one table, see above")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads starts at 1; OLake reads a missing or 0 max_threads as 3")
    kind = "parquet" if args.destination == "parquet" else "arrow" if args.arrow else "legacy"
    streams = []
    for text in args.stream:
        try:
            streams.append(parse_stream(text, args.source))
        except (OSError, ValueError) as error:
            sys.exit(f"--stream {text}: {error}")
    fixed = {key: value for key, value in {"parquet_file_mb": args.max_file_size_mb, "batch_rows": args.destination_buffer_size}.items() if value}
    base = dict(PROFILE)

    def on(sizes):
        """The limit on a release with these sizes."""
        PROFILE.update({**base, **sizes, **fixed})
        return limit(args.source, kind, args.threads, streams)

    release, sizes, unseen, unsure = load_profile(args.release, args.source, kind)
    tested, expected = {tag: on(different) for tag, different in TESTED.items()}, on(sizes)
    safe, name, peak = on({**sizes, "growth": sizes.get("growth", 1) * unseen})  # the last one: all below is for these sizes
    print(f"memory limit: {safe:g} GB with {args.threads} thread(s) (docker run --memory={safe * 1000:.0f}m, Kubernetes {safe * 1000:.0f}M)")
    capped = with_caps(peak)

    def caps(result):
        java = f" -e JAVA_TOOL_OPTIONS=-Xmx{result['heap_cap'] / MB:.0f}m" if result["heap_cap"] else ""
        size = in_steps(result["capped"], 1)
        return f"{size:g} GB (docker run --memory={size * 1000:.0f}m -e GOMEMLIMIT={result['go_cap'] / MB:.0f}MiB{java})"

    if in_steps(peak["capped"], 1) <= safe:  # else the caps need more than the limit without them
        print(f"with caps: {caps(peak)}")
    print(f"expected peak without caps: {(peak['go'] + peak['java']) / GB:.1f} GB: Go {peak['go'] / GB:.1f}, Java {peak['java'] / GB:.1f}")
    reads = [s for s in streams if s["sync_mode"] != "full_refresh" and args.source != "kafka"]
    alone = parts(args.source, kind, args.threads, streams)
    if alone:
        room = "; the limit is higher, for a table that reads its changes while the backfill of another one still runs" if max(part[0] for part in alone) < safe else ""
        print(f"each part alone, without caps: backfill {alone[0][0]:g} GB, then {sum(s['changes'] for s in reads):,.0f} changes {alone[1][0]:g} GB{room}")
    guessed = [s for s in reads if "changes" not in s["given"]]
    if guessed:
        more = {n: limit(args.source, kind, args.threads, [{**s, "changes": n * s["changes"]} if s in guessed else s for s in streams]) for n in (3, 10)}
        print("if more rows change: " + ", ".join(f"{value:g} GB ({with_caps(result):g} with caps) for {n} times as many" for n, (value, _, result) in more.items()))
    print(f"for OLake {release}")
    if args.release == "latest":  # nobody said which release runs
        most = max(tested, key=lambda tag: tested[tag][0])
        if tested[most][0] > safe:
            print(f"an older release needs more: {tested[most][0]:g} GB ({with_caps(tested[most][2]):g} with caps) on {most}")
    if unsure:
        table = {f"as on {NEWEST}": tested[NEWEST]}
        if expected != tested[NEWEST]:
            table["for this release"] = expected
        if unseen > 1:
            table[f"with {unseen - 1:.0%} more, the limit above"] = safe, name, peak
        print("estimates: " + ", ".join(f"{value:g} GB ({with_caps(result):g} with caps) {label}" for label, (value, _, result) in table.items()))
    unknown = [s for s in streams if not_measured(args.source, kind, args.threads, s)]
    # Limits up to 12 GB were at most 5 GB above the peak of a sync, larger ones up to 64 GB (with caps 23 GB): tables rarely need
    # their most at the same moment. One of 5 GB or less cannot be far off. A test only repeats backfills and Kafka syncs: none when
    # the changes need more. Else what they need comes on top, because a table can read them beside the backfill of another.
    if (safe > 12 or (unsure or unknown) and safe > 5) and (args.source == "kafka" or all(s["backfill"] for s in streams)) and (
            not alone or alone[0][0] > alone[1][0]):
        least, most = minutes_to_test(args.source, args.threads, streams)
        note = f", --max-minutes={most} lets it run that long" if most > 60 else ""
        add = f"; it reads no changes: add {alone[1][0]:g} GB for them, with caps {caps(alone[1][2])}" if alone else ""
        print(f"test: scripts/measure_sync.py measures it in about {least} to {most} minutes{note}{add}")
    for s in streams:
        changes = "" if s["sync_mode"] == "full_refresh" else f", {s['changes']:,.0f} changes{' (a guess: 1% of the rows)' if s in guessed else ''}"
        rows = chunk_rows(args.source, s)
        counts = "/".join(dict.fromkeys(f"{count:,.0f}" for count in chunk_partitions(s, rows)[:args.threads]))
        counts = f", {counts} in a chunk" if s["partitions"] > 1 else ""
        chunk = f"{counts}, about {math.ceil(s['rows'] / rows):,} chunk(s) of up to {rows:,.0f} rows" if s["backfill"] else ""
        # the need of a Parquet destination does not depend on these
        values = "" if kind == "parquet" else f" ({s['wide'] - 1:.0f} with many values, {s['texts']:.0f} of them text)"
        update_type = "" if kind == "parquet" else f", {s['update_type']}"
        ratio = f"{s['ratio']:.2g}" if "ratio" in s["given"] else "0.2 to 0.5, not measured" if kind == "legacy" else f"{s['ratio']:.2g}, not measured"
        print(f"read: {s['name']} {s['sync_mode']}{' with state' if s['state'] else ''}, {s['rows']:,.0f} rows of {s['avg']:,.0f} bytes "
              f"(largest {s['max']:,.0f}, stored {s['stored']:,.0f}, ratio {ratio}), {s['cols'] - 3:.0f} columns{values}, "
              f"{s['partitions']:,.0f} partitions in the destination{chunk}{changes}{update_type}")
    options = {f"{n} thread(s)": limit(args.source, kind, n, streams) for n in {max(1, args.threads // 2), 1} if safe > 12}
    options["ratio measured, at best"] = limit(args.source, kind, args.threads, shrunk(streams))
    if args.source != "oracle":  # nobody can count them there
        options["chunk_partitions measured, at best"] = limit(args.source, kind, args.threads, [{"chunk_partitions": [1], **s} for s in streams])
    if not any(s["state"] and s["sync_mode"] != "full_refresh" for s in streams):
        # a table that already holds data needs clear-destination and a new backfill for these
        note = "" if all(s["sync_mode"] == "full_refresh" for s in streams) else " (only before the very first run)"
        options["no partitions, ever" + note] = limit(args.source, kind, args.threads, [{**s, "partitions": 1} for s in streams])
        if kind == "parquet":
            for other in ("legacy", "arrow"):
                options[f"Iceberg {other} writer{note}"] = limit(args.source, other, args.threads, streams)
    if kind != "parquet":
        other = "arrow" if kind == "legacy" else "legacy"
        options[f"Iceberg {other} writer"] = limit(args.source, other, args.threads, streams)
    cheaper = [f"{option} {value:g} GB ({with_caps(result):g} with caps)" for option, (value, _, result) in options.items()
               if value < 0.8 * safe or with_caps(result) < 0.8 * capped]
    if cheaper:
        print("lower with: " + ", ".join(cheaper))
    for s in unknown:
        print(f"not measured: {s['name']} {', '.join(not_measured(args.source, kind, args.threads, s))}")


if __name__ == "__main__":
    main()
