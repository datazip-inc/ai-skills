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
  wide         new values that a row brings, all columns together: 1 for an id, 0.3 for a column with 3,000 different values, 0 for a
               status. Counted in 10,000 rows, or in 10,000 and in 100,000, as 17.7/14.6 (70% of cols, less from 19 columns)
  texts        how much of that is text or a UUID, not numbers or dates (half of it, less when avg is small)
  nulls        Iceberg arrow writer: how empty the columns with those values are, 0.9 when every tenth row fills them (0)
  partitions   different partition values in the table (1)
  at_once      how many of them get rows at the same moment while OLake reads: 1 for the day or month of rows that come in the order
               of time, 5 for that and 5 regions, all of them for a customer or a city (the worse of 1 and all)
  chunk_partitions  different partition values in 2 GB of the table as OLake reads it: the most, or those of the --threads
               pieces that hold the most, as 794/203; other pieces share what is left (from partitions and at_once)
  ratio        compressed size / source size in the destination (0.4; Iceberg legacy writer: 0.2 or 0.4, whichever needs more)
  sync_mode    full_refresh, incremental, cdc or strict_cdc (full_refresh; strict_cdc for kafka)
  state        yes when an earlier run finished the backfill of this table (no)
  primary_key  SQL Server: no when the table has none (yes)
  preserve_toast_values  Postgres CDC: yes when source.json sets it (no)
  changes      changed rows that one run reads, unless sync_mode is full_refresh (1% of rows; all rows for kafka)
  files_on_s3  Iceberg: no when its files are not in S3 or MinIO (yes)
  update_type  eq, pos, dv, or append (eq; append for kafka and s3)
  topic_partitions  Kafka: partitions of the topic, which limit how many threads read it (--threads)
  row_group    S3: rows in the largest row group of the Parquet files (0)
  file_rows    S3: rows in the largest file, when it is over 2 GB (0)
  sample       a .csv file with a header, or a file with one JSON row per line: fills avg, max, cols, wide, texts, nulls and ratio
Numbers take K, M, G. What each part of the formula stands for: references/memory-model.md
"""
import argparse, csv, functools, http.client, itertools, json, math, re, sys, urllib.error, urllib.request, zlib
from typing import Callable, NamedTuple

MB, GB = 1 << 20, 1e9  # OLake's own sizes are in MB of 1024 x 1024 bytes. The limit is in decimal GB: Docker's m gives 5% more
RELEASES = "https://github.com/datazip-inc/olake-go/releases/latest"
CODE = "https://raw.githubusercontent.com/datazip-inc/olake-go/{}/{}"
COMPARE = "https://api.github.com/repos/datazip-inc/olake-go/compare/{}...{}"
# Releases whose syncs stayed under these limits, the newest first, and the sizes they have different from PROFILE
TESTED = {"v1.3.2": {}, "v1.3.1": {"batch_mb": 1024, "check_rows": 100}, "v1.3.0": {"batch_mb": 1024, "check_rows": 100}}
NEWEST = next(iter(TESTED))  # any other release is compared with this one
UNSEEN = 1.25  # room for a release whose changes nobody could judge, see "Releases" in references/memory-model.md
READABLE = 500  # so many changed lines are printed, for the agent to judge
# The sizes the formulas work with. growth: the memory of a release compared with NEWEST. extra_copies: of a batch, which its changed code keeps
PROFILE = {"batch_rows": 10000, "batch_mb": 64, "chunk_mb": 2048, "arrow_file_mb": 512, "parquet_file_mb": 512, "check_rows": 10, "growth": 1,
           "extra_copies": 0}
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
          "topic_partitions", "at_once")
YES_OR_NO = {"state": "no", "primary_key": "yes", "preserve_toast_values": "no", "files_on_s3": "yes"}  # and what they are when nobody says
MAY_BE_ZERO = ("big", "wide", "texts", "nulls", "changes", "row_group", "file_rows")
ONE_WRITER_PER_STREAM = ("postgres", "mysql")  # their CDC keeps every stream's writer open, whatever max_threads is
STORED_NEEDED = {"postgres": 2048, "oracle": 4096, "db2": 4096, "mongodb": 0}  # bytes per row from which they are stored compressed or apart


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
        raise ValueError(f"{key}={text} has to be above 0 (no statistics yet? analyze the table first; no partitions: 1)")
    return result


EMPTY = "", "null"
WIDE_ROWS = 10_000, 100_000  # in so many rows wide is counted
# More than 12 digits, or a 0 in front, are a code (an ISBN, a bar code), which a database stores as text
NUMBER_OR_DATE = re.compile(r"-?(0|[1-9]\d{0,11})?(\.\d+)?(e[-+]?\d+)?|\d{4}-\d\d-\d\d([ T].*)?", re.IGNORECASE)


class Column(NamedTuple):
    """A column of the destination, or count columns that are alike."""
    count: float
    size: float  # bytes of a value
    text: bool
    filled: float  # the share of the rows that have a value
    new: Callable  # how many new values a row brings, in so many rows


def from_sample(path, source):
    """Row size, columns, how many new values a row brings, how many of them are text, how empty their columns are, and how well the
    rows compress."""
    is_csv = path.lower().endswith(".csv")
    csv.field_size_limit(1 << 30)
    try:
        with open(path, newline="", encoding="utf-8") as f:
            lines = [line for line in f if line.strip()]
        rows = list(csv.DictReader(lines) if is_csv else map(json.loads, lines))
    except (ValueError, csv.Error) as error:
        raise ValueError(f"{path}: write one JSON row per line, or a .csv with a header ({error})") from None
    rows = [{k: v for k, v in row.items() if k} for row in rows if isinstance(row, dict)]
    is_text = {k for row in rows for k, v in row.items() if isinstance(v, (dict, list)) or
               isinstance(v, str) and v.lower() not in EMPTY and not NUMBER_OR_DATE.fullmatch(v)}
    rows = [{k: v if isinstance(v, str) else json.dumps(v) for k, v in row.items()} for row in rows]
    if not any(any(row.values()) for row in rows):
        raise ValueError(f"{path}: no rows found, write one JSON row per line, or a .csv with a header")
    values = {key: [row.get(key, "") for row in rows] for key in dict.fromkeys(key for row in rows for key in row)}
    if is_csv and len(values) == 1 and re.search(r"[;|\t]", *values):
        raise ValueError(f"{path}: separate the columns with commas")
    if source in ("kafka", "mongodb", "s3"):  # OLake reads whole lines, with the names of the fields, quotes and commas
        sizes = [len(line.encode()) for line in (lines[1:] if is_csv else lines)]
    else:
        sizes = [sum(len(v.encode()) for v in row.values()) for row in rows]
    columns = []
    for key, column in values.items():
        filled = [v for v in column if v.lower() not in EMPTY]
        if filled:
            size = len("".join(filled).encode()) / len(filled) if key in is_text else 8
            columns.append(Column(1, size, key in is_text, len(filled) / len(rows), new_values(column)))
    new, new_100k = ([c.new(count) for c in columns] for count in WIDE_ROWS)
    compressed = sum(len(zlib.compress("\n".join(column).encode(), 1)) for column in values.values())
    return {"avg": sum(sizes) / len(rows), "max": max(sizes), "cols": len(values), "wide": [sum(new), sum(new_100k)],
            "texts": sum(count for count, c in zip(new, columns) if c.text),
            "nulls": sum(new) and 1 - sum(new) / sum(count / c.filled for count, c in zip(new, columns)),
            "ratio": min(1, compressed / sum(sizes)), "columns": columns}


def new_values(column):
    """A function: how many new values each of so many rows brings to a column. The first and the last third of the sample tell: they share
    none when the values go on changing, as ids or the orders of order lines do, and the more, the shorter the list that the values come
    from."""
    third = max(1, len(column) // 3)
    whole, first, last = ({v for v in part if v.lower() not in EMPTY} for part in (column, column[:third], column[third:][-third:]))
    if not first & last:
        return lambda rows: len(whole) / len(column)
    one = (len(first) + len(last)) / 2
    again = len(first | last) / one - 1  # the share of a third that the one before did not have
    return lambda rows: one / (1 - again) * (1 - again ** (rows / third)) / rows


def parse_stream(text, source):
    """One --stream as a dict: the keys of the help above with the defaults filled in, and more. backfill: this run reads the whole
    table. given: the sizes and counts that somebody gave. columns: a Column for each one of a sample, unless they were described.
    many_rows: wide in a file of many rows. in_table: the partitions, which stay here when limit() tries fewer of them, as it tries
    place (see PLACES) and object_ids (MongoDB, see chunk_rows)."""
    parts = [part.strip() for part in text.split(",")]
    if not all("=" in part for part in parts):
        raise ValueError("write key=value,key=value, and numbers without thousands separators")
    given = dict(part.split("=", 1) for part in parts)
    if len(given) < len(parts):
        raise ValueError("a key is there twice: write one --stream for each table")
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
    lists = {key: sorted((number(key, n) for n in given.pop(key).split("/")), reverse=True) for key in ("wide", "chunk_partitions") if key in given}
    s.update(lists)
    s.update({key: number(key, value) for key, value in given.items()})
    if {"cols", "wide", "texts", "nulls"} & {*lists, *given}:  # somebody described them
        s.pop("columns", None)
    if "rows" not in s or "avg" not in s:
        raise ValueError("rows and avg (or sample) are required")
    if "changes" in s and s["sync_mode"] == "full_refresh":
        raise ValueError("changes needs sync_mode=cdc, strict_cdc or incremental: full_refresh reads the whole table")
    if "chunk_partitions" in s and "partitions" not in s:
        raise ValueError("chunk_partitions needs partitions, the number in the whole table")
    if s.get("nulls", 0) >= 1 or "ratio" in given and s["ratio"] > 1:
        raise ValueError("ratio and nulls are shares: ratio=0.2 for rows that shrink to a fifth, nulls below 1")
    s["backfill"] = s["sync_mode"] == "full_refresh" or not s["state"] and s["sync_mode"] != "strict_cdc"
    if s["backfill"] and "stored" not in s and (s["avg"] > STORED_NEEDED.get(source, math.inf) or source == "s3" and s.get("row_group")):
        raise ValueError("add stored=<bytes per row on disk> (oracle and db2: without LOB columns), OLake cuts chunks by it; not known: "
                         "200 for oracle and db2, else avg / 4")
    if "wide" in s:
        s["wide"], s["many_rows"] = s["wide"][0], s["wide"][-1]
    s["given"] = set(s)
    s.setdefault("stored", s["avg"])
    s["max"] = max(s.get("max", 4 * s["avg"]), s["avg"])
    s.setdefault("cols", 20)
    s["wide"] = min(s.get("wide", min(0.7 * s["cols"], max(3 * math.sqrt(s["cols"]), s["cols"] / 4))), s["cols"]) + 1  # _olake_id
    s["many_rows"] = min(s["wide"], s.get("many_rows", 0.85 * s["wide"]) + 1)
    s["texts"] = min(s.get("texts", min(s["wide"] / 2, max(0, s["avg"] - 4 * s["cols"]) / 8)), s["wide"])
    s.setdefault("nulls", 0)
    s["cols"] += 3  # _olake_id, _op_type and _olake_timestamp
    s["names"] = 14 if source in ("kafka", "mongodb") else 0  # bytes of a field name in a document, which no column holds
    values = max(0.25, 1 - s["names"] * (s["cols"] - 3) / s["avg"])  # their share of a document
    s.setdefault("ratio", min(0.4 * values, s["stored"] / s["avg"] if source in ("mongodb", "s3") else 1))
    s.setdefault("changes", s["rows"] if source == "kafka" else 0.01 * s["rows"])
    s.setdefault("big", min(100, s["rows"] * s["avg"] / s["max"]))
    if s["max"] <= MB:
        s["big"] = 0
    s.setdefault("partitions", 1)
    s["in_table"] = s["partitions"]
    s.setdefault("at_once", s["partitions"])
    s["place"], s["object_ids"] = 0, source == "mongodb"
    s.setdefault("row_group", 0)
    s.setdefault("file_rows", 0)
    return s


def chunk_rows(source, s):
    """Rows of one backfill chunk: about 2 GB as the source stores them. MongoDB, when every _id is an ObjectId: 4 GB of documents, or
    2 million of them. S3: at least one file."""
    size = PROFILE["chunk_mb"] * MB
    in_chunk = min(2 * size / s["avg"], 2e6) if s["object_ids"] else max(size / s["stored"], s["file_rows"])
    return min(s["rows"], max(1, in_chunk))


PLACES = 0, 1 / 4, 1  # in a table: its start, where a chunk holds an average number of partition values, and its end
# A row on disk as somebody told it, or with 10% of its page free and a header of 30 bytes: the chunks are smaller then, but more of them
ROW_ON_DISK = (1, 0), (1.1, 30)


def open_chunks(source, s, threads):
    """[(rows, partition values)] of the backfill chunks that are open at the same moment, at one of PLACES. A table grows, so its first
    months are small: the first chunk holds many of them, and the last ones half of their share, but large ones. Measured counts replace
    that."""
    size, given = chunk_rows(source, s), s.get("chunk_partitions", [])
    chunks = s["rows"] / size
    total = max(int(chunks), min(threads, math.ceil(chunks)))  # what is left after the last full chunk counts when all are open together
    count = min(threads, total)
    first = int(s["place"] * (total - count))
    result = []
    for n in range(first, first + count):
        values = s["in_table"] * (math.sqrt(min(1, (n + 1) / chunks)) - math.sqrt(n / chunks)) + 2 * s["at_once"]
        if n < len(given):
            values = given[n]
        elif given:  # the other chunks share the partitions that are left, and some go on in the next chunk
            values = min(given[-1], (s["in_table"] - sum(given)) / (chunks - len(given)) + 2 * s["at_once"])
        result.append((min(size, s["rows"] - n * size), max(1, min(s["partitions"], s["in_table"], values))))
    return result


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


def arrow_files(s, per_file, parts, growing, batch_rows, text_size):
    """What the open files of an arrow writer hold in Go, and the compressed bytes of one that has all its rows. growing: how many of the
    files get rows at the same moment, the others are complete and wait for the end. The sizes are those of the arrow-go library."""
    full = PROFILE["arrow_file_mb"] * MB
    written = batch_rows * s["avg"] * s["ratio"]
    if "columns" in s:  # and those of OLake: every _olake_id is new
        columns = [*s["columns"], Column(1, 8, False, 1, lambda _: 1), Column(2, 8, False, 1, lambda _: 0)]
    else:
        fewer, many = WIDE_ROWS
        wide = s["wide"] - (s["wide"] - s["many_rows"]) * min(1, max(0, math.log(per_file / fewer, many / fewer)))
        filled = max(1 - s["nulls"], wide / s["cols"])  # the share of the rows in which a column with new values has one
        texts = s["texts"] / s["wide"] * wide / filled
        columns = [Column(wide / filled - texts, 8, False, filled, lambda _: filled),
                   Column(texts, max(8, text_size), True, filled, lambda _: filled),
                   Column(s["cols"] - wide / filled, 8, False, 1, lambda _: 0)]
    new = [c.new(per_file) for c in columns]
    all_values = sum(c.count * c.size * share for c, share in zip(columns, new))

    def compressed(rows):
        """The size of a file is checked after each batch, and a batch that ends just under it takes one more: twice the size with 1 GB
        batches."""
        return min(full + written, max(2 * full, written), rows * s["avg"] * s["ratio"])

    def numbers(values):
        """A column that remembers its values holds the number of each in 4 bytes and in a buffer that doubles, until its
        page has 1 MB: after 2 million when few of them differ. Those need about a byte each more."""
        values = max(1, min(values, 2 * MB))
        return 4 * 2 ** math.ceil(math.log2(values)) + values

    def remembered(c):
        """Bytes of a value that is remembered. Numbers need more: what is short may be one."""
        return c.size + 4 if c.text and ("texts" in s["given"] or c.size > 64) else 8

    def held_by(c, rows, share):
        """A column remembers its values until they fill 2 MB: in 1,024 slots of 24 bytes for a number and 16 for a text, four times as many
        whenever half are taken. From then on it holds an open page, which closes at 1 MB and after a whole batch, in about five
        copies, and its compressed pages in a buffer that doubles when it is full."""
        values, size = rows * share, remembered(c)  # share: of the rows that bring a new value
        if values * size > 2 * MB:
            return min(2.7 * rows * c.filled * c.size, max(5 * MB, 7 * batch_rows / growing * c.size)) + 1.5 * compressed(rows) * c.size * share / all_values
        slots = 1024
        while 2 * values >= slots:
            slots *= 4
        return (share > 0) * slots * (24 if size == 8 else 16) + (0 if size == 8 else 2 * values * size) + numbers(rows * c.filled)

    def held(rows):
        """No two files are the same: a third of them have 15% less rows, a third 15% more."""
        return sum(c.count * held_by(c, rows * part, share) for c, share in zip(columns, new) for part in (0.85, 1, 1.15)) / 3

    # a file that grows holds the most at its end, or just before columns forget their values. Of many such moments a few are enough
    moments = sorted({min(per_file, 2 * MB / remembered(c) / share / 1.15) for c, share in zip(columns, new) if share})
    most = max(map(held, [per_file, *moments[::len(moments) // 4 or 1]]))
    return growing * most + (parts - growing) * held(per_file), compressed(per_file)


PAGE = 250e3  # of a Parquet destination


def page_bounds(size):
    """Every Parquet page (250 KB, or one value) keeps its smallest and largest value until the files are closed: their share of the rows."""
    return 9 if size > 32 * MB else 4.2 / math.ceil(PAGE / size)


class Writer(NamedTuple):
    """Live bytes that one open writer needs."""
    go: float
    java: float = 0
    full: float = 0  # a full file, which can be on its way to Java at any moment
    last: float = 0  # a file that is not full, sent when the writer closes
    batch: float = 0  # one batch on its way to Java


def writer(kind, s, n, changed):
    """The need of one writer that writes n rows before it closes its files."""
    avg, cols, ratio, parts = s["avg"], s["cols"], s["ratio"], min(s["partitions"], n)
    per_file = n / parts
    growing = min(parts, 2 * s["at_once"])  # files that get rows at the same moment
    text = max(0, avg - (8 + s["names"]) * cols)  # bytes of long values in a row
    texts = s["texts"]
    batch_rows = min(n, PROFILE["batch_rows"], max(1, PROFILE["batch_mb"] * MB / avg))
    batch = max(batch_rows * avg, s["max"] if s["max"] > PROFILE["batch_mb"] * MB else 0)
    more = PROFILE["extra_copies"]
    go = (2 + more) * (1.1 * batch + 60 * batch_rows * cols) + (s["max"] if s["max"] > MB else 0)  # one batch filling, one being written
    raw = n * avg

    if kind == "parquet":
        # share of the rows in pages that are not full yet, one for each column of a file
        unflushed = min(1, parts * ((cols - texts) * min(8 * per_file, PAGE) + texts * min(text / max(1, texts) * per_file, PAGE)) / raw)
        files = 1.06 * min(min(1, 1.25 * ratio) * raw, parts * PROFILE["parquet_file_mb"] * MB)
        bounds = max(page_bounds(avg) * raw, page_bounds(s["max"]) * min(raw, s["big"] * s["max"]))
        # A column of an open file has 3 to 5 buffers that start at 4 KB and double. Beside the values they hold 5 bytes for every
        # row, NULL or not, and 8 more for a text: with the doubling, 18 fits the measured files. About 16,000 rows fill its pages.
        open_files = 5e5 * parts + cols * max(20e3 * parts, 2e3 * parts + 18 * min(n, 16e3 * parts))
        go += open_files + unflushed * 1.4 * raw + (1 - unflushed) * files + bounds
        return Writer(go, batch=batch)

    changed_keys = changed and s["update_type"] == "eq"  # every one is remembered until the commit: arrow in Go, legacy in Java
    index = 140 * n if s["update_type"] in ("pos", "dv") or changed_keys and kind == "arrow" else 0
    if kind == "arrow":
        held, file = arrow_files(s, per_file, parts, growing, batch_rows, text / max(1, texts))
        go += batch + index + held + 32e3 * parts * cols  # the batch is copied once more, into an Arrow record
        fills = n * avg * ratio > 0.75 * PROFILE["arrow_file_mb"] * MB  # a sample gives the ratio a quarter too small
        return Writer(go, full=file * fills, last=file * (not fills), batch=batch)

    check = PROFILE["check_rows"]  # Parquet looks at the size of its pages and row groups once in so many rows
    group = min(per_file, max(check, 128 * MB / (avg * ratio)))  # rows of an open row group
    values = min(group, 20000)  # a column remembers its different values until its first page closes, after 20,000 rows
    # text stays as it is until its page closes: after 1 MB in a column or those 20,000 rows
    open_rows = min(values, max(check, max(1, s["texts"]) * MB / max(1, text)))
    pages = parts * min(170 * MB, open_rows * text + (group - open_rows) * avg * ratio)
    unchecked = min(n, check * parts)  # rows since the last check; those over 1 MB exist raw, encoded and compressed
    big = min(s["big"], unchecked)
    pages += 4 * min(raw, big * s["max"] + ((unchecked - big) * avg if avg > MB else 0))
    # A dictionary of up to 2 MB stays when it saves space: for values that come back on a few rows (order ids, seconds), taken as
    # nearly half of the wide columns or 15% of all, whichever is more, and for texts that come from a list (ids of another table),
    # taken as every third text
    repeated = 150 * min(s["wide"], max(0.15 * cols, 0.45 * s["wide"])) * min(group / 4, MB / 8) + 230 * texts / 3 * max(0, min(group, 52e3) - values)
    # after that page a complete file lets go of its numbers, and keeps texts, which come back more often
    numbers = (parts if per_file <= 20000 else growing) * 60 * s["wide"]
    java = (3 + more) * batch + values * (numbers + parts * 110 * texts) + parts * (repeated + 20e3 * cols + 1.2e6) + pages
    if changed_keys:
        java += 260 * n * (1 if s["files_on_s3"] else 1.7)  # files outside S3: each key can hold a copy of the path
    return Writer(go + index, java, batch=batch)


def need(kind, writers, threads, beside=0, overlap=0.9, old_values=0):
    """The limit in bytes for writers that are open at the same moment, and for the live Go bytes beside them. The last files are
    sent by up to threads writers at once. old_values: Java, for reading old values back. kind parquet: Go alone, without
    Java."""
    sizes = [w.go for w in writers]
    uploads = [w.full for w in writers] + sorted((w.last for w in writers), reverse=True)[:threads]
    sent = 0.4 * max(uploads) + 0.6 * sum(uploads)  # further ones at the same moment have not all arrived
    live = 0.17 * GB + beside + max(sizes) + overlap * (sum(sizes) - max(sizes)) + 1.5 * sent  # Go copies a file into a buffer that doubles
    go = 0.05 * GB + (2.1 if kind == "parquet" else 2.25) * live  # Go frees memory when the heap has doubled
    if kind == "parquet":
        return 1.15 * go + 0.1 * GB
    if kind == "arrow":
        java = 0.35 * GB + 6 * sent + old_values
        return 1.15 * (go + java)
    heaps = [w.java for w in writers]
    java = 0.1 * GB + max(heaps) + overlap * (sum(heaps) - max(heaps))
    busy = min(threads, len(writers))
    outside_heap = go + 0.17 * GB + 0.04 * GB * busy + sum(w.batch for w in writers)  # a batch of each writer is on its way to Java
    # The JVM may grow its heap to 75% of the limit, so the other 25% should hold Go and the JVM's own memory, which grows
    # with the heap (4.5% of it): 1 / (0.25 - 0.045 * 0.75) = 4.6.
    # When those are large, room for the heap the JVM really grows to is enough.
    spare = min(1.7 * java, 3 * GB) + (2 + 0.5 * busy) * GB
    room = min(4.6 * outside_heap, 1.15 * outside_heap + 1.3 * java + spare)
    return max(room, 1.3 * java / 0.75)


def estimate(source, kind, threads, streams):
    """The limit in bytes for each phase of the sync."""
    def open_writer(s, rows, changed=False):
        w = writer(kind, s, max(1, rows), changed)
        read = reader(source, s, rows, w.batch)
        return w._replace(go=w.go + read)

    def of_one_table(writers):
        """A table closes one writer at a time, so only one of them sends its last file."""
        return writers[:1] + [w._replace(last=0) for w in writers[1:]]

    def of_one_topic(s):
        """A Kafka partition is read by one reader. Keys can bring twice its share to one of them."""
        readers = min(threads, math.ceil(s.get("topic_partitions", threads)))
        shares = [max(1 / readers, min(0.5, 2 / readers)), *[1 / readers] * (readers - 1)]
        return of_one_table([open_writer(s, s["changes"] * share, True) for share in shares])

    # pos and dv open a row index for every table when the sync starts
    indexes = sum(0.2 * GB if source == "kafka" else min(90 * s["rows"], 0.2 * GB)
                  for s in streams if kind != "parquet" and s["update_type"] in ("pos", "dv"))
    if source == "kafka":  # no backfill: the readers have fetch buffers, and each keeps a writer open for every topic
        writers = [w for s in streams for w in of_one_topic(s)]
        closing = threads * min(threads, len(streams))  # at the end every reader closes up to max_threads writers at once
        return [need(kind, writers, closing if kind == "arrow" else threads, indexes + (0.3 + 0.04 * threads) * GB)]

    def largest(writers, count):
        """count writers with the most Go, Java, upload and batch bytes found in any of them: safe for every choice of writers."""
        return [Writer(*sizes) for sizes in zip(*(sorted(part, reverse=True)[:count] for part in zip(*writers)))]

    in_turn, beside_cdc, shared = [], [], []  # shared: the writers one CDC thread keeps open together
    for s in streams:
        one_cdc_thread = source in ONE_WRITER_PER_STREAM and "cdc" in s["sync_mode"]
        writers = []
        if s["backfill"]:
            chunks = [open_writer({**s, "partitions": count}, rows) for rows, count in open_chunks(source, s, threads)]
            writers += of_one_table(largest(chunks, threads))
        if s["sync_mode"] != "full_refresh":
            (shared if one_cdc_thread else writers).append(open_writer(s, s["changes"], True))
        in_turn += writers
        if not one_cdc_thread:  # CDC starts when the backfills of its tables are done
            beside_cdc += writers
    phases = []
    # To cut the chunks of a table without a primary key OLake lists all its pages of 8 KB: 8 bytes each, twice whenever the list
    # grows. It does so for all tables at the same moment, and beside the chunks of those that are ready.
    page_lists = sum(8 * s["rows"] * s["stored"] / 8192 for s in streams if source == "mssql" and s["backfill"] and not s["primary_key"])
    if page_lists:
        phases.append(need("parquet", [Writer(go=page_lists)], 1))
    if in_turn:  # the backfills, and the changes of tables that a thread reads one after the other
        beside = indexes + (page_lists if len(streams) > 1 else 0)
        phases.append(need(kind, largest(in_turn, threads), threads, beside))
    if shared:  # the CDC of all tables together
        queue = binlog_queue([s for s in streams if "cdc" in s["sync_mode"]]) if source == "mysql" else 0
        # Java reads the old values of unchanged large columns from four files at the same moment
        old_values = 5.5 * GB if source == "postgres" and any(s["preserve_toast_values"] for s in streams) else 0
        phases.append(need(kind, shared + largest(beside_cdc, threads - 1), threads, indexes + queue, 1, old_values))
    return phases


def in_steps(size, least=0):
    """Bytes as GB, the next half up."""
    return max(least, math.ceil(size / GB * 2) / 2)


def shrunk(streams):
    """The tables when their rows shrink to a fifth, as logs and JSON often do, unless the ratio was measured."""
    return [s if "ratio" in s["given"] else {**s, "ratio": 0.2} for s in streams]


def limit(source, kind, threads, streams):
    """The limit of a sync in GB, for the worst case: the rows of a chunk in 1, 2, 4 ... or all partitions of a table, chunks from each
    of PLACES and of both sizes in ROW_ON_DISK, both ways OLake cuts a MongoDB collection, and all threads on one table or on the
    largest of all tables."""
    def most(tables):
        return max(estimate(source, kind, threads, tables))

    powers = range(int(max(s["partitions"] for s in streams)).bit_length() + 1)
    spreads = [[{**s, "partitions": min(s["partitions"], 2 ** power), "at_once": s["at_once"] if "at_once" in s["given"] else at_once,
                 "place": place, "stored": filled * s["stored"] + header, "object_ids": object_ids} for s in streams]
               for power in powers for at_once in (1, math.inf) for place in PLACES for filled, header in ROW_ON_DISK
               for object_ids in {False, source == "mongodb"}]
    if kind == "legacy":  # the better they compress, the more rows one row group holds, with all their different values
        spreads = [*spreads, *map(shrunk, spreads)]
    # every table in the spread that needs the most for this table alone
    worst = [max(tables, key=lambda table: most([table])) for tables in zip(*spreads)]
    return in_steps(max(map(most, [*spreads, worst])) * PROFILE["growth"], 2)


def limits_alone(source, kind, threads, streams):
    """What the backfills and the changes of a sync need when each is alone: two limits. None when it has only one of them."""
    reads = [{**s, "backfill": False} for s in streams if s["sync_mode"] != "full_refresh"]
    if source == "kafka" or not reads or not any(s["backfill"] for s in streams):
        return None
    backfills = [{**s, "changes": 1, "preserve_toast_values": False} for s in streams]
    return limit(source, kind, threads, backfills), limit(source, kind, threads, reads)


@functools.cache
def code(release, path):
    with urllib.request.urlopen(CODE.format(release, path), timeout=10) as response:
        return response.read().decode()


def size_in_code(release, key):
    """10000, int64(64)*1024*1024 or int64(512*1024*1024), in the unit of PROFILE. Written in any other way it is an error, not a guess."""
    path, before, unit = SIZES_IN_CODE[key]
    value = re.search(before + r"""((?:int64|[\d()* ])+)(?=[,/"\n])""", code(release, path))
    if not value:
        raise ValueError(f"{key} is not where it was in {path}")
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
    if kind == "parquet":  # without a test of its own: it shares its reader and its batches with the legacy writer
        own = own or [ratio for key, ratio in ratios.items() if key[1].startswith("legacy")]
    if not own:
        raise ValueError(f"no memory tests of the {kind} writer to compare with")
    return max(1, *own)


def without_comments(line):
    """A changed line of a patch without its spaces and comments. Empty when it holds no code, or a size the script reads by itself."""
    line = " ".join(re.sub(r"(^|\s)//.*", "", line[1:]).split())
    no_code = re.fullmatch(r'(/\*|\*( |/|$)).*|\W*|(import|package) .*|([\w.]+ )?"[\w./-]+"', line)
    return "" if no_code or any(re.search(before, line) for _, before, _ in SIZES_IN_CODE.values()) else line


def changed_code(release, source, kind):
    """The lines that differ from NEWEST in the code a sync of this source and writer runs, each file below its name."""
    others = "|".join(other for other in SOURCES if other != source)
    writers = {"parquet": "iceberg", "arrow": "parquet|iceberg/legacy-writer", "legacy": "parquet|iceberg/arrow-writer"}[kind]
    not_used = re.compile(rf"(drivers|pkg)/({others})/|destination/({writers})/|(.*/)?(tests?|testutils)/|.*_test\.go")
    # a new version of the libraries that write the files counts, any other dependency does not
    library = re.compile(r"[+-].*(parquet|arrow|iceberg).*\d")
    with urllib.request.urlopen(COMPARE.format(NEWEST, release), timeout=10) as response:
        diff = json.load(response)
    if diff["status"] == "behind" or len(diff["files"]) >= 300:  # GitHub lists no files for an older release, and never more than 300
        raise ValueError("an older release, or 300 changed files and more")
    lines = []
    for file in diff["files"]:
        name, patch = file["filename"], file.get("patch", "").splitlines()
        if re.fullmatch(r"go\.mod|.*/pom\.xml", name):
            patch = [line for line in patch if library.match(line)]
        elif not name.endswith((".go", ".java")) or not_used.match(name):
            continue
        elif file["changes"] and not patch:
            raise ValueError(f"{name} has too many for GitHub to show")
        found = []
        for changed, block in itertools.groupby(patch, lambda line: line[:1] in ("+", "-")):
            pairs = [(line[0], text) for line in block if changed and (text := without_comments(line))]
            if [text for sign, text in pairs if sign == "-"] != [text for sign, text in pairs if sign == "+"]:  # else only a comment changed
                found += [sign + text for sign, text in pairs]
        lines += found and [name, *found]
    if len(lines) > READABLE:
        raise ValueError(f"{len(lines)} changed lines of code in this sync")
    return lines


def version(release):
    """v1.3.2 as [1, 3, 2], to compare it. latest and staging: []."""
    return [int(part) for part in re.findall(r"\d+", release)]


def load_profile(release, source, kind, extra_copies=None):
    """What is known about a release: (the line that says what the limit is based on, its sizes and growth, how much more memory it may
    need than that, the changed code to judge). extra_copies: what the agent found in that code."""
    release = "v" + release if release[:1].isdigit() else release
    numbers = version(release)
    if numbers and release.startswith("v") and numbers < [0, 9, 1]:
        sys.exit(f"{release}: before v0.9.1 a batch of OLake has no limit in bytes, so there is no estimate. Upgrade first.")
    like = [*TESTED][-1] if numbers and numbers < version(NEWEST) else NEWEST
    sizes, problem, changed = {**PROFILE, **TESTED[like]}, None, []  # a size that cannot be read is that of the nearest tested release
    try:
        if release == "latest":
            with urllib.request.urlopen(RELEASES, timeout=10) as response:
                release = response.geturl().rsplit("/", 1)[-1]
        if release in TESTED:
            return f"{release}, tested", TESTED[release], 1, []
        for key in SIZES_IN_CODE:
            try:
                sizes[key] = size_in_code(release, key)
            except (urllib.error.HTTPError, ValueError) as error:  # moved or renamed: the others still count
                problem = error
        sizes["growth"] = growth(release, kind, sizes["batch_mb"] == {**PROFILE, **TESTED[NEWEST]}["batch_mb"])
        changed = [] if problem else changed_code(release, source, kind)
    except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
        problem = error
    if changed and extra_copies is None:
        problem = "its changed code is not judged"
    based_on = f"the sizes in its code and {sizes['growth']:.2f} x the memory of {NEWEST}, as in its tests"
    if problem:
        return f"{release}, NOT CHECKED ({problem}): {based_on}, as far as they are known, and a quarter more", sizes, UNSEEN, changed
    copies = f", and {extra_copies} more copies of a batch" if extra_copies else ""
    return f"{release}, not tested, but checked: {based_on}{copies}", {**sizes, "extra_copies": extra_copies or 0}, 1, []


def not_measured(source, kind, s):
    """{fact: a value that needs little} for the facts of a table that only the user can look up and that nobody gave."""
    partitioned = s["partitions"] > 1
    many_values = partitioned and kind != "parquet" and s["cols"] > 5  # normalization off: 2 columns and those of OLake
    chunks_known = "chunk_partitions" in s["given"]
    even = s["partitions"] * chunk_rows(source, s) / s["rows"] + 2 * s["at_once"]  # in a chunk, when all partitions are of the same size
    facts = {"ratio": {"ratio": 0.2}, "wide": many_values and {"wide": s["wide"] / 2, "many_rows": s["many_rows"] / 2, "texts": s["texts"] / 2},
             "at_once": partitioned and not chunks_known and {"at_once": 1},
             "chunk_partitions": s["backfill"] and "at_once" in s["given"] and even < s["partitions"] and {"chunk_partitions": [even]},
             "topic_partitions": source == "kafka" and {"topic_partitions": 1}}
    return {fact: best for fact, best in facts.items() if best and fact not in s["given"]}


def minutes_to_test(source, threads, streams):
    """(least, most) minutes of measure_sync.py: until all threads were on every table once at 90 MB/s, and the whole sync at
    10 MB/s, the speeds of the measured syncs. Kafka is always read to the end."""
    first = sum((s["rows"] if source == "kafka" else min(s["rows"], threads * chunk_rows(source, s))) * s["avg"] for s in streams)
    whole = sum(s["rows"] * s["avg"] for s in streams)
    return [math.ceil(size / speed / 60) + 1 for size, speed in ((first, 90e6), (whole, 10e6))]


def what_was_read(source, kind, threads, s):
    """All facts of a table that count, given or assumed, for the user to check."""
    changes = "" if s["sync_mode"] == "full_refresh" else f", {s['changes']:,.0f} changes"
    if changes and source != "kafka" and "changes" not in s["given"]:
        changes += " (a guess: 1% of the rows)"
    chunk = ""
    if s["backfill"]:
        rows = chunk_rows(source, s)
        counts = [count for place in PLACES for _, count in open_chunks(source, {**s, "place": place}, threads)]
        spread = " to ".join(dict.fromkeys(f"{count:,.0f}" for count in (min(counts), max(counts))))
        chunk = (f", {spread} in a chunk" if s["partitions"] > 1 else "") + f", about {math.ceil(s['rows'] / rows):,} chunk(s) of up to {rows:,.0f} rows"
    # the need of a Parquet destination does not depend on these
    values = "" if kind == "parquet" else f" (a row brings {s['wide'] - 1:.3g} new values, {s['texts']:.2g} of them text)"
    update_type = "" if kind == "parquet" else f", {s['update_type']}"
    if changes and kind == "legacy" and s["update_type"] == "eq":
        update_type += ", files in S3" if s["files_on_s3"] else ", files not in S3"
    partitions = f"{s['partitions']:,.0f} partitions in the destination" if "partitions" in s["given"] else "no partitions in the destination (a guess: ask)"
    if s["partitions"] > 1:
        partitions += f" ({s['at_once']:,.0f} at the same moment)" if "at_once" in s["given"] else " (1 or all at the same moment, not measured)"
    ratio = f"{s['ratio']:.2g}" if "ratio" in s["given"] else "0.2 to 0.4, not measured" if kind == "legacy" else f"{s['ratio']:.2g}, not measured"
    return (f"{s['name']} {s['sync_mode']}{' with state' if s['state'] else ''}, {s['rows']:,.0f} rows of {s['avg']:,.0f} bytes "
            f"(largest {s['max']:,.0f}, stored {s['stored']:,.0f}, ratio {ratio}), {s['cols'] - 3:.0f} columns{values}, "
            f"{partitions}{chunk}{changes}{update_type}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, choices=SOURCES)
    parser.add_argument("--destination", required=True, choices=["iceberg", "parquet"])
    parser.add_argument("--arrow", action="store_true", help="iceberg with arrow_writes: true")
    parser.add_argument("--threads", type=int, default=3, help="max_threads of the source config (3, as in OLake)")
    parser.add_argument("--release", default="latest", help="OLake release, for example v1.4.0 (latest)")
    parser.add_argument("--max-file-size-mb", type=float, help="max_file_size_mb of a Parquet destination, when set")
    parser.add_argument("--destination-buffer-size", type=int, help="the sync flag of the same name, when set")
    parser.add_argument("--extra-copies", type=int, help="for the agent, after it read the lines of `changed code`: how many copies of a batch they "
                                                         "keep that the release before did not, 0 for none")
    parser.add_argument("--stream", action="append", required=True, metavar="KEY=VALUE,...", help="one table, see above")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads starts at 1; OLake reads a missing or 0 max_threads as 3")
    if args.extra_copies is not None and args.extra_copies < 0:
        parser.error("--extra-copies is 0 or more")
    # the writer: parquet, or one of the two of Iceberg
    kind = "parquet" if args.destination == "parquet" else "arrow" if args.arrow else "legacy"
    streams = []
    for text in args.stream:
        try:
            streams.append(parse_stream(text, args.source))
        except (OSError, ValueError) as error:
            sys.exit(f"--stream {text}: {error}")
    fixed = {key: value for key, value in {"parquet_file_mb": args.max_file_size_mb, "batch_rows": args.destination_buffer_size}.items() if value}
    base = dict(PROFILE)

    def need_of(tables, writer=kind, threads=args.threads):
        return limit(args.source, writer, threads, tables)

    def on(sizes):
        """What the sync needs on a release with these sizes, which stay in PROFILE."""
        PROFILE.update({**base, **sizes, **fixed})
        return need_of(streams)

    release, sizes, unseen, changed = load_profile(args.release, args.source, kind, args.extra_copies)
    tested = {tag: on(different) for tag, different in TESTED.items()}
    expected = on(sizes)
    growth_and_room = sizes.get("growth", 1) * unseen
    safe = on({**sizes, "growth": growth_and_room})  # the last call: all lines below work with these sizes
    unsure = growth_and_room > 1
    print(f"memory limit: {safe:g} GB with {args.threads} thread(s) (docker run --memory={safe * 1000:.0f}m, Kubernetes {safe * 1000:.0f}M)")
    reads = [s for s in streams if s["sync_mode"] != "full_refresh" and args.source != "kafka"]
    alone = limits_alone(args.source, kind, args.threads, streams)
    if alone:
        backfill, change_read = alone
        room = ""
        if max(alone) < safe:
            room = "; the limit is higher, for a table that reads its changes while the backfill of another one still runs"
        print(f"each part alone: backfill {backfill:g} GB, then {sum(s['changes'] for s in reads):,.0f} changes {change_read:g} GB{room}")
    guessed = [s for s in reads if "changes" not in s["given"]]
    if guessed:
        more = {n: need_of([{**s, "changes": n * s["changes"]} if s in guessed else s for s in streams]) for n in (3, 10)}
        names = ", ".join(s["name"] for s in guessed)
        print("if more rows change: " + ", ".join(f"{gb:g} GB for {n} times as many" for n, gb in more.items()) + f", in {names}")
    print(f"for OLake {release}")
    if args.release == "latest":  # nobody said which release runs
        most = max(tested, key=tested.get)
        if tested[most] > safe:
            print(f"an older release needs more: {tested[most]:g} GB on {most}")
    if unsure:
        table = {f"as on {NEWEST}": tested[NEWEST]}
        if expected != tested[NEWEST]:
            table["for this release"] = expected
        if unseen > 1:
            table[f"with {unseen - 1:.0%} more, the limit above"] = safe
        print("estimates: " + ", ".join(f"{gb:g} GB {label}" for label, gb in table.items()))

    def clearly_lower(gb):
        return gb < 0.8 * safe

    def at_best(facts):
        """The limit when these facts are measured and need little."""
        tables = [dict(s) for s in streams]
        for table in tables:
            for fact, best in not_measured(args.source, kind, table).items():
                if fact in facts:
                    table.update(best, given=table["given"] | {fact})
        return need_of(tables)

    facts = ["wide", "at_once", "chunk_partitions", "topic_partitions"]
    if safe > 12:  # a file of sample rows is not worth it for a few GB
        facts.append("ratio")
    unknown = [fact for fact in facts if clearly_lower(at_best([fact]))]
    if not unknown and clearly_lower(at_best(facts)):  # some help only together
        unknown = facts
    # Limits over 12 GB can be far too high, because threads rarely need their most at the same moment. One of 5 GB or less cannot be
    # far off. A test only repeats backfills and Kafka syncs: none when the changes need more. Else what they need comes on top,
    # because a table can read them beside the backfill of another.
    if (safe > 12 or (unsure or unknown) and safe > 5) and (args.source == "kafka" or all(s["backfill"] for s in streams)) and (
            not alone or backfill > change_read):
        least, most = minutes_to_test(args.source, args.threads, streams)
        note = f", --max-minutes={most} lets it run that long" if most > 60 else ""
        add = f"; it reads no changes: add {change_read:g} GB for them" if alone else ""
        least, most = (f"{minutes} minutes" if minutes < 120 else f"{minutes / 60:.0f} hours" for minutes in (least, most))
        print(f"test: scripts/measure_sync.py measures it in about {least} to {most}{note}{add}")
    for s in streams:
        print(f"read: {what_was_read(args.source, kind, args.threads, s)}")
    options = {f"{n} thread(s)": need_of(streams, threads=n) for n in {max(1, args.threads // 2), 1} if safe > 12}
    if not any(s["state"] and s["sync_mode"] != "full_refresh" for s in streams):
        # a table that already holds data needs clear-destination and a new backfill for these
        note = "" if all(s["sync_mode"] == "full_refresh" for s in streams) else " (only before the very first run)"
        options["no partitions, ever" + note] = need_of([{**s, "partitions": 1, "in_table": 1} for s in streams])
        if kind == "parquet":
            for other in ("legacy", "arrow"):
                options[f"Iceberg {other} writer{note}"] = need_of(streams, other)
    if kind != "parquet":
        other = "arrow" if kind == "legacy" else "legacy"
        options[f"Iceberg {other} writer"] = need_of(streams, other)
    cheaper = [f"{option} {gb:g} GB" for option, gb in options.items() if clearly_lower(gb)]
    if cheaper:
        print("lower with: " + ", ".join(cheaper))
    if unknown:
        asked = [(s["name"], [fact for fact in unknown if fact in not_measured(args.source, kind, s)]) for s in streams]
        print(f"not measured: {'; '.join(f'{name} ' + ', '.join(facts) for name, facts in asked if facts)}")
    for s in streams:
        if args.source == "s3" and "row_group" not in s["given"]:
            print(f"too low for Parquet files: {s['name']} row_group is not given")
    if changed:
        print(f"changed code: since {NEWEST}, judge it and run again with --extra-copies", *changed, sep="\n")


if __name__ == "__main__":
    main()
