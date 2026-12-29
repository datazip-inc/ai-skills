#!/usr/bin/env python3
"""Check the limits of olake-memory-sizing against measured syncs: above the container limit a sync was killed at or the
peak it had when it finished, and at most 2.5 times a limit it finished in. Add a row for every sync that is
killed at its estimate. Then what the scripts make of a release nobody measured, and of the configs and the log of a test sync."""
import argparse
import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "olake-go/skills/features/olake-memory-sizing/scripts"))
import estimate_memory as em
import measure_sync as ms

ROW_1K = "rows=8M,avg=900,max=950,cols=16,wide=13,ratio=0.46"
ROW_100K = "rows=80000,avg=102400,max=103000,stored=102400,cols=6,wide=5,ratio=0.92"
COLS_200 = "rows=3M,avg=1290,max=1300,cols=200,wide=133,ratio=0.56"
DOUBLES = "avg=172,max=180,cols=22,wide=21,texts=0"
CDC = "avg=115,max=140,cols=7,wide=6,sync_mode=cdc,state=yes"
CDC_10M = "rows=20M,changes=10M,update_type=eq," + CDC
BIG_ROWS = "rows=40100,avg=41200,max=16.4M,stored=41200,big=100,cols=4,wide=3,ratio=0.92"
# rows in the order of their partitions, by day
EVENTS = "rows=4.2M,avg=1970,max=1980,stored=2048,cols=4,wide=4,texts=1,partitions=105,chunk_partitions=27,"
LOG_8K = "rows=1M,avg=7980,max=8000,stored=1800,cols=4,wide=4,texts=1,ratio=0.14,partitions=30"
# test tables that were synced more than once, with another writer or another number of threads
MOVES = "rows=15.4M,avg=242,max=609,cols=34,wide=12.4/10.5,texts=7.8,partitions=365,at_once=1,update_type=pos"
STAYS = "rows=12.6M,avg=559,max=1204,stored=542,cols=39,wide=13/10.6,texts=7.1,partitions=96,at_once=1,sync_mode=incremental,changes=1"
TICKETS = "rows=80M,avg=110,max=135,cols=14,wide=4.3/4,texts=1,partitions=36,at_once=1"
FREIGHT = "rows=2.1M,avg=1083,max=1531,cols=40,wide=19.6/14.1,texts=10.2,partitions=392,at_once=1,sync_mode=incremental"
FLOWERS = "rows=4.7M,avg=974,max=1285,stored=414,cols=23,wide=9.1/8.3,texts=6,partitions=40,at_once=1,sync_mode=cdc,changes=15K"
ADVERTS = "rows=2.3M,avg=547,max=980,cols=22,wide=10.7/9.6,texts=4.1,partitions=25,at_once=25,sync_mode=cdc,state=yes,changes=3.63M,update_type=dv"
CELLS = "rows=9M,avg=431,max=458,cols=20,partitions=330,at_once=30,topic_partitions=8"
BINS = "rows=26M,avg=116,max=365,cols=25,wide=9.1/6.8,texts=1.7,nulls=0.18,partitions=5,at_once=1,update_type="
PROFILE = dict(em.PROFILE)
RELEASE_SIZES = {**em.TESTED, "before v1.3.2": {"check_rows": 100}}  # a build between two releases: batches of 64 MB, and a look every 100 rows
# source, writer, threads, streams, GB it needs (killed at, or its peak), GB it finished in (None: not measured), release
RUNS = [
    ("postgres", "legacy", 4, [ROW_1K], 4.75, 5.5, "before v1.3.2"),
    ("postgres", "legacy", 1, [ROW_1K + ",partitions=1000"], 7, 9.5, "before v1.3.2"),
    ("postgres", "legacy", 1, [COLS_200], 3.81, 5.5, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=20,avg=67M,max=67M,stored=67M,cols=6,ratio=0.92"], 8.47, 9, "before v1.3.2"),
    ("postgres", "legacy", 1, [ROW_100K], 14.8, 18, "v1.3.1"),
    ("postgres", "legacy", 1, [BIG_ROWS], 9.6, 14, "before v1.3.2"),
    ("postgres", "legacy", 1, [CDC_10M], 4.37, None, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=20M,changes=10M,update_type=pos," + CDC], 4.16, None, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=520K,avg=3800,stored=3800,cols=120,wide=119,texts=59,partitions=33,ratio=0.6"], 11.99, 14, "before v1.3.2"),
    ("postgres", "legacy", 8, ["rows=378M,avg=170,cols=27"], 7.2, 7.5, "before v1.3.2"),
    ("postgres", "legacy", 8, ["rows=102M,avg=161,max=181,cols=27,wide=7,texts=0,partitions=705,chunk_partitions=134"], 29.64, 40, "before v1.3.2"),
    ("postgres", "legacy", 1, [COLS_200 + ",partitions=33"], 13.48, 14, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=3M,avg=1290,cols=200,partitions=33"], 13.48, 14, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=2.3M,avg=820,cols=20,wide=19,texts=12,partitions=33"], 5, 5.5, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=2.3M,avg=820,cols=20,partitions=33"], 5, 5.5, "before v1.3.2"),
    # not syncs, the Java writers alone: 60 files of orders with UUID references ran out of a heap of 2.8 GB, 36 files of
    # order lines out of 2.6 GB
    ("postgres", "legacy", 1, ["rows=5.46M,avg=196,cols=10,wide=7,texts=4,partitions=60"], 3.8, None, "before v1.3.2"),
    ("postgres", "legacy", 1, ["rows=60M,avg=142,cols=14,wide=4,texts=1,partitions=36"], 3.7, None, "before v1.3.2"),
    ("postgres", "arrow", 1, [ROW_1K], 7.65, 8, "before v1.3.2"),
    ("postgres", "arrow", 1, [ROW_100K], 10.23, 14, "before v1.3.2"),
    ("postgres", "arrow", 1, [ROW_100K], 21.68, 24.5, "v1.3.1"),
    ("postgres", "arrow", 4, [ROW_1K + ",partitions=33"], 30, None, "before v1.3.2"),  # killed at 30
    ("postgres", "arrow", 1, [COLS_200 + ",partitions=33"], 24, None, "before v1.3.2"),
    ("postgres", "arrow", 3, ["rows=105M,avg=85,cols=7,partitions=24"], 23.12, 25.5, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=1.02M,avg=172,max=180,cols=22,partitions=4"], 5.13, 8, "before v1.3.2"),  # 20 columns of random doubles, killed at 4
    ("postgres", "arrow", 1, [DOUBLES + ",rows=5.1M,partitions=20"], 25.74, 30, "before v1.3.2"),
    ("postgres", "arrow", 1, [DOUBLES + ",rows=2.8M,partitions=20"], 19.07, 30.5, "before v1.3.2"),
    ("postgres", "arrow", 1, [DOUBLES + ",rows=2.66M,partitions=20"], 19.51, 22.5, "before v1.3.2"),
    ("postgres", "arrow", 1, [DOUBLES + ",rows=1.38M,partitions=40"], 11.03, 12.5, "before v1.3.2"),
    ("postgres", "arrow", 1, [DOUBLES + ",rows=1.6M,partitions=40"], 11.47, 16, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=4M,avg=240,cols=9,wide=8,texts=5,partitions=20"], 7.85, 11.5, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=3M,avg=402,max=410,cols=12,wide=11,texts=10,partitions=20"], 7.72, 10, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=2.9M,avg=142,max=145,cols=12,wide=11,texts=10,partitions=20"], 9.19, 18, "before v1.3.2"),
    # columns that are mostly NULL: 40 of doubles, 60 of UUIDs, and 20 of doubles that are half NULL
    ("postgres", "arrow", 1, ["rows=2.8M,avg=118,max=271,cols=42,wide=5.3,texts=0,nulls=0.87,partitions=2"], 4.5, 8, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=2.8M,avg=283,max=607,cols=62,wide=7.3,texts=7.2,nulls=0.88,partitions=2"], 3.97, 8, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=2.72M,avg=204,max=321,cols=22,wide=11.1,texts=0,nulls=0.47,partitions=10"], 9.54, 14.5, "before v1.3.2"),
    ("postgres", "arrow", 1, [BIG_ROWS], 9.98, 13, "before v1.3.2"),
    ("postgres", "arrow", 2, [EVENTS + "ratio=1"], 28.82, 37.5, "v1.3.2"),  # killed at 25.5
    ("postgres", "arrow", 1, [CDC_10M], 5.06, None, "before v1.3.2"),
    ("postgres", "arrow", 1, ["rows=12M,changes=13.9M,update_type=pos," + CDC, "rows=800K,changes=750K,update_type=pos," + CDC], 9.0, 18, "before v1.3.2"),
    ("postgres", "parquet", 4, [ROW_1K], 3.74, None, "before v1.3.2"),
    ("postgres", "parquet", 8, ["rows=110M,avg=60,cols=6,partitions=416,chunk_partitions=191"], 16.3, None, "before v1.3.2"),
    ("postgres", "parquet", 1, ["rows=850K,avg=562,cols=60,partitions=85"], 4.4, 10, "before v1.3.2"),
    ("postgres", "parquet", 1, ["rows=3.4M,avg=134,cols=14,partitions=200"], 2.76, 10, "before v1.3.2"),
    ("postgres", "parquet", 1, [BIG_ROWS], 13.79, 22, "before v1.3.2"),
    ("postgres", "parquet", 1, [ROW_100K], 9.27, 16, "v1.3.1"),
    ("postgres", "parquet", 1, ["rows=250,avg=10.5M,max=10.5M,stored=10.5M,cols=6,ratio=0.92"], 18, None, "before v1.3.2"),
    ("mysql", "legacy", 1, ["rows=3.9M,avg=330,cols=40,partitions=30,sync_mode=cdc,state=yes,changes=6.2M",
                            "rows=4000,avg=60K,max=105K,cols=5,partitions=30,sync_mode=cdc,state=yes,changes=12000"], 8.5, 23.5, "before v1.3.2"),
    ("mysql", "parquet", 1, ["rows=6000,avg=102K,max=103K,cols=6"], 2.45, 4, "before v1.3.2"),
    ("mysql", "legacy", 1, ["rows=60,avg=120K,cols=3,partitions=30,sync_mode=cdc,state=yes,changes=15000"], 6.93, 18, "before v1.3.2"),
    ("mssql", "parquet", 8, ["rows=1.4M,avg=800,max=5100,cols=92,partitions=1125"], 8.56, 13, "before v1.3.2"),
    ("mssql", "arrow", 3, ["rows=1.2M,avg=1200,cols=180,wide=81,partitions=10,sync_mode=cdc,update_type=pos",
                           "rows=3M,avg=150,cols=6,partitions=10,sync_mode=cdc,update_type=pos"], 16.1, None, "before v1.3.2"),
    ("oracle", "arrow", 1, ["rows=10K,avg=102K,max=103K,cols=6,stored=200"], 6.37, 11, "before v1.3.2"),
    ("oracle", "legacy", 1, ["rows=700,avg=4M,max=4M,cols=6,ratio=0.92,stored=200"], 22.72, 24, "before v1.3.2"),
    ("mongodb", "arrow", 2, ["rows=500K,avg=169K,max=200K,stored=120K,cols=2"], 12.7, 19, "before v1.3.2"),
    ("mongodb", "parquet", 6, ["rows=3.5M,avg=680,max=15M,big=80,stored=421,cols=2", "rows=20K,avg=80,stored=20,cols=2"], 10.5, 15.5, "before v1.3.2"),
    ("s3", "legacy", 1, ["rows=2M,avg=900,max=950,cols=16,wide=13,ratio=0.46,stored=900,row_group=1M"], 4.75, None, "before v1.3.2"),
    ("kafka", "arrow", 4, ["rows=3.2M,avg=1000,max=1050,cols=16,wide=13,ratio=0.46"], 12.77, 22, "before v1.3.2"),
    ("kafka", "arrow", 4, ["rows=1.02M,avg=1000,max=1050,cols=2,wide=1,ratio=0.46"] * 4, 17.83, 30, "before v1.3.2"),
    ("postgres", "legacy", 6, ["rows=1.7M,avg=1943,max=9672,stored=2057,cols=7,wide=6,texts=2,partitions=122,chunk_partitions=112",
                               "rows=260K,avg=7656,max=20062,stored=8739,cols=7,wide=5,texts=1,partitions=18", "rows=5M,avg=131,cols=8,wide=7,texts=3,partitions=18",
                               "rows=9000,avg=205K,max=15.7M,stored=142K,cols=10,big=90"], 11.19, 15, "v1.3.2"),
    ("postgres", "legacy", 1, ["rows=60000,avg=29750,max=29800,stored=30500,cols=13,wide=11,texts=10,partitions=100,ratio=0.55"], 4.32, 5, "v1.3.2"),
    # tables like those of users, with the facts a user would know
    ("postgres", "legacy", 4, ["rows=24M,avg=493,max=1391,cols=34,partitions=36,at_once=1"], 8.45, 18.5, "v1.3.2"),
    ("mysql", "arrow", 4, ["rows=12M,avg=1178,max=11K,cols=30,update_type=pos,ratio=0.17"], 11.35, 13, "v1.3.2"),
    ("kafka", "legacy", 8, ["rows=12M,avg=913,max=2K,cols=33,topic_partitions=8"], 7.67, 20, "v1.3.2"),
    ("kafka", "parquet", 3, ["rows=6.5M,avg=533,cols=23,topic_partitions=6", "rows=3.5M,avg=1301,cols=26,topic_partitions=3"], 5.55, 7, "v1.3.2"),
    ("db2", "legacy", 4, ["rows=14M,avg=715,max=1495,cols=28,update_type=pos", "rows=1800,avg=124,cols=10,update_type=pos"], 9.6, 12, "v1.3.2"),  # killed at 8.5
    ("mongodb", "arrow", 3, ["rows=6M,avg=2117,max=4540,stored=924,cols=2,sync_mode=cdc,update_type=dv,changes=300K"], 19.08, 22, "v1.3.2"),
    ("mssql", "legacy", 4, ["rows=15M,avg=635,max=2600,cols=30,wide=14,texts=6,partitions=365,at_once=1,sync_mode=incremental,update_type=dv,changes=1"],
     24.12, 29, "v1.3.2"),  # killed at 17
    ("oracle", "parquet", 6, ["rows=140K,avg=11056,max=20.3K,stored=303,cols=13,partitions=8,at_once=1", "rows=15.3M,avg=350,stored=348,cols=20,partitions=8,at_once=1"],
     4.82, 6, "v1.3.2"),
    ("s3", "arrow", 4, ["rows=19.2M,avg=905,max=1014,stored=475,row_group=214000,cols=33"], 28.66, 31.5, "v1.3.2"),
    ("postgres", "legacy", 4, ["rows=22M,avg=142,cols=12,sync_mode=cdc,state=yes,changes=20.5M", "rows=5M,avg=174,cols=11,sync_mode=cdc,state=yes,changes=4M",
                               "rows=1M,avg=174,cols=12,sync_mode=cdc,state=yes,changes=500K"], 8.4, 9, "v1.3.2"),
    ("oracle", "legacy", 4, ["rows=15M,avg=95,cols=15,partitions=22,at_once=22,wide=8,texts=1"], 3.04, 4.5, "before v1.3.2"),
    ("db2", "legacy", 5, ["rows=2.4M,avg=216,cols=20,partitions=29,wide=8,texts=4", "rows=4M,avg=133,cols=14,partitions=29,wide=8,texts=1",
                          "rows=3.5M,avg=165,cols=11,partitions=29,wide=6,texts=2", "rows=500K,avg=309,cols=38,partitions=29,wide=19,texts=0"], 5.19, 8, "before v1.3.2"),
    ("db2", "parquet", 3, ["rows=500K,avg=3K,stored=1500,cols=420,partitions=9,at_once=9"], 4.59, 11, "before v1.3.2"),
    ("s3", "legacy", 6, ["rows=12M,avg=282,max=308,stored=34,ratio=0.18,cols=17,partitions=120,at_once=5,sync_mode=incremental,update_type=pos"], 7.47, 18, "before v1.3.2"),
    ("s3", "arrow", 3, ["rows=408K,avg=4577,max=10414,cols=24,partitions=20,at_once=20,sync_mode=incremental,state=yes,changes=400K,update_type=dv"], 3.99, 9.5, "before v1.3.2"),
    ("kafka", "legacy", 8, ["rows=15M,avg=255,cols=2,partitions=10,at_once=1"], 7.78, 18, "before v1.3.2"),
    ("mysql", "parquet", 1, ["rows=100K,avg=7300,max=48K,cols=12,partitions=6,sync_mode=cdc,state=yes,changes=110K",
                             "rows=5.2M,avg=70,cols=9,partitions=6,sync_mode=cdc,state=yes,changes=5.1M"], 3.16, 5, "before v1.3.2"),
    ("mongodb", "arrow", 3, ["rows=4.8M,avg=364,max=1090,cols=2,stored=91,partitions=40,sync_mode=cdc,update_type=pos"], 5.03, 11, "before v1.3.2"),
    ("mysql", "parquet", 8, ["rows=5M,avg=369,max=1978,cols=74,wide=9.4,texts=2.9,partitions=24,at_once=24"], 3.26, 4, "v1.3.2"),
    ("kafka", "arrow", 12, ["rows=14M,avg=699,max=945,cols=27,wide=11.3/6.3,texts=4.5,partitions=140,at_once=10,topic_partitions=12"], 53.5, None, "v1.3.2"),
    ("kafka", "arrow", 1, ["rows=14M,avg=699,max=945,cols=27,wide=11.3/6.3,texts=4.5,partitions=140,at_once=10,topic_partitions=12"], 27.04, 40, "v1.3.2"),
    ("mongodb", "legacy", 2, ["rows=220K,avg=53185,max=114236,stored=19788,cols=2,partitions=9,at_once=9,sync_mode=incremental,changes=1K,update_type=dv"],
     4.65, 6, "v1.3.2"),
    ("postgres", "arrow", 1, ["rows=150M,avg=70,max=76,stored=79,cols=7,wide=3.9/3.7,texts=0.7,partitions=1001,at_once=1"], 33.03, 37.5, "v1.3.2"),
    ("postgres", "legacy", 5, ["rows=150M,avg=70,max=76,stored=79,cols=7,wide=3.9/3.7,texts=0.7,partitions=1001,at_once=1"], 21.28, 26.5, "v1.3.2"),
    ("oracle", "legacy", 4, ["rows=26M,avg=310,cols=27,wide=10.4/8.7,texts=5.3,partitions=58,at_once=11,sync_mode=incremental,changes=30K"], 17.35, 21, "v1.3.2"),
    ("mssql", "arrow", 4, ["rows=14M,avg=716,max=2480,cols=130,wide=17.7/14.6,texts=4,sync_mode=cdc,changes=268K,update_type=pos"], 27.55, 33.5, "v1.3.2"),
    ("s3", "legacy", 3, ["rows=30M,avg=259,max=454,cols=24,wide=7.8,texts=4.4,partitions=32,at_once=32"], 14.67, 15.5, "v1.3.2"),
    ("db2", "arrow", 1, ["rows=18M,avg=457,max=753,cols=40,wide=19.6/15.1,texts=6.9,partitions=320,at_once=320,update_type=dv"], 27.64, 32, "v1.3.2"),
    ("mysql", "legacy", 3, ["rows=28M,avg=150,max=206,cols=18,wide=7.1/6.9,texts=2,partitions=45,at_once=12,sync_mode=cdc,state=yes,changes=10.4M,update_type=pos",
                            "rows=3M,avg=120,cols=13,sync_mode=cdc,state=yes,changes=1.6M,update_type=pos"], 6.63, 7.5, "v1.3.2"),
    ("postgres", "parquet", 10, ["rows=9M,avg=107,max=120,cols=10,wide=6.8/5.8,texts=1,partitions=144,at_once=1",
                                 "rows=900K,avg=1111,max=3674,cols=14,wide=8,texts=2,partitions=144,at_once=1", "rows=420K,avg=136,cols=12"], 2.39, 3, "v1.3.2"),
    ("mysql", "legacy", 3, ["rows=30M,avg=258,max=520,cols=25,wide=6.3/4.4,texts=2.4"], 3.51, 3, "v1.3.2"),
    ("mssql", "parquet", 2, ["rows=14.5M,avg=325,max=1040,cols=34,wide=17.3/13.2,texts=4.5,partitions=48,at_once=1"], 4.27, 5, "v1.3.2"),
    ("postgres", "arrow", 2, ["rows=8.5M,avg=568,max=1567,stored=563,cols=26,wide=10.3/8,texts=3.9,nulls=0.06,sync_mode=incremental,changes=18K,update_type=pos"],
     9.27, 11, "v1.3.2"),
    ("db2", "legacy", 2, ["rows=5.3M,avg=414,max=806,cols=27,wide=10.7/9.3,texts=4.6,partitions=10,at_once=10,sync_mode=incremental,state=yes,changes=2.5M",
                          "rows=9M,avg=170,max=195,cols=14,wide=7.9/7.1,texts=3.1,sync_mode=incremental,state=yes,changes=3.5M"], 5.3, 5.5, "v1.3.2"),
    ("oracle", "arrow", 3, ["rows=21.5M,avg=311,max=729,cols=30,wide=14.6/11.7,texts=6.5,nulls=0.05,partitions=60,at_once=1,chunk_partitions=19/18/16,update_type=dv"],
     30.68, 37, "v1.3.2"),
    ("mongodb", "parquet", 1, ["rows=370K,avg=16120,max=50K,stored=6742,cols=2"], 4.15, 5, "v1.3.2"),  # killed at 4
    ("kafka", "legacy", 5, ["rows=4.8M,avg=1758,max=7K,cols=23,wide=8.9/7.4,texts=5.1,partitions=48,at_once=4,topic_partitions=5"], 12.5, 11, "v1.3.2"),
    ("s3", "parquet", 4, ["rows=25.2M,avg=367,max=389,cols=18,wide=0.3/0,texts=0,ratio=0.18,partitions=12,at_once=12"], 3.55, 4.5, "v1.3.2"),
    ("mysql", "arrow", 2, ["rows=20.2M,avg=289,max=300,cols=13,wide=10.6/10.5,texts=4,partitions=16,at_once=16,sync_mode=cdc,state=yes,changes=7.07M,update_type=dv"],
     11.28, 13.5, "v1.3.2"),
    # two large tables that are just over 2 GB: one full chunk each, and a small one
    ("postgres", "legacy", 6, ["rows=27M,avg=122,max=127,stored=91,cols=10,wide=5,texts=0,partitions=4,at_once=1,sync_mode=incremental,changes=1,update_type=pos",
                               "rows=21.5M,avg=136,max=170,stored=119,cols=14,wide=5.5,texts=1,sync_mode=incremental,changes=1,update_type=pos",
                               "rows=2.5M,avg=279,max=694,stored=228,cols=49,wide=9.2,texts=4.9,sync_mode=cdc,changes=1,update_type=pos",
                               "rows=3M,avg=257,max=286,stored=241,cols=21,wide=8.7,texts=4.4,sync_mode=cdc,changes=1,update_type=pos",
                               "rows=4K,avg=80,cols=10,update_type=pos"], 14.85, 17.5, "v1.3.2"),  # killed at 14
    ("mysql", "arrow", 2, ["rows=17M,avg=289,max=300,cols=13,wide=10.6/10.5,texts=4,partitions=16,at_once=16,sync_mode=cdc,changes=1,update_type=dv"],
     18.84, 25, "v1.3.2"),  # killed at 16
    ("postgres", "legacy", 3, ["rows=26M,avg=277,max=459,stored=260,cols=30,wide=9.2/7.5,texts=2.5,partitions=48,at_once=1,update_type=dv"], 13.91, 16, "v1.3.2"),
    ("mssql", "legacy", 2, ["rows=12.7M,avg=356,max=571,cols=32,wide=12.6/10.9,texts=6,partitions=60,at_once=1"], 5.04, 6.5, "v1.3.2"),
    ("mysql", "arrow", 4, ["rows=29.5M,avg=302,max=342,cols=28,wide=12.3/10,texts=3.7,nulls=0.06,partitions=42,at_once=1,chunk_partitions=20,sync_mode=incremental,changes=1"],
     22.93, 28, "v1.3.2"),
    ("mysql", "legacy", 4, ["rows=29.5M,avg=302,max=342,cols=28,wide=12.3/10,texts=3.7,partitions=42,at_once=1,chunk_partitions=20,sync_mode=incremental,changes=1"],
     8.36, 17.5, "v1.3.2"),
    ("oracle", "parquet", 3, ["rows=7.8M,avg=317,stored=258,cols=24", "rows=24M,avg=202,stored=156,cols=20"], 3.34, 4, "v1.3.2"),
    ("db2", "parquet", 4, ["rows=11M,avg=227,max=254,stored=210,cols=18,partitions=364,at_once=1"], 6.53, 8, "v1.3.2"),
    # 341 files of 30,000 rows: java.lang.OutOfMemoryError at 9
    ("db2", "legacy", 4, ["rows=11M,avg=227,max=254,stored=210,cols=18,wide=7.9/6.5,texts=3.9,partitions=364,at_once=1"], 9, 13.5, "v1.3.2"),
    ("kafka", "arrow", 6, ["rows=6M,avg=1328,max=1359,cols=60,wide=13.2/8.7,texts=2.1,topic_partitions=6"], 9.64, 12, "v1.3.2"),
    ("kafka", "arrow", 1, ["rows=6M,avg=1328,max=1359,cols=60,wide=13.2/8.7,texts=2.1,topic_partitions=6"], 6.92, 12, "v1.3.2"),
    ("mongodb", "legacy", 2, ["rows=2M,avg=1251,max=1285,stored=570,cols=20,wide=15.2/15,texts=9.2,sync_mode=cdc,state=yes,changes=1M,update_type=pos"], 1.88, 2.5, "v1.3.2"),
    ("s3", "arrow", 2, ["rows=11.7M,avg=398,max=588,cols=150,wide=13.3/9.9,texts=3.6,nulls=0.867,partitions=8,at_once=8"], 10.69, 50, "v1.3.2"),  # finished in 13 as well: a sample shows how empty each column is
    ("mysql", "legacy", 5, ["rows=2.6M,avg=373,max=903,cols=26,wide=12.6/11,texts=2.8,partitions=9,at_once=1,sync_mode=cdc,update_type=dv",
                            "rows=5M,avg=102,cols=12,wide=4.2/3.6,texts=0,sync_mode=cdc,update_type=dv", "rows=2.3M,avg=149,cols=14,wide=8.7/7.7,texts=2,sync_mode=cdc,update_type=dv",
                            "rows=2.2M,avg=80,cols=8,sync_mode=cdc,update_type=dv", "rows=1.2M,avg=130,cols=12,sync_mode=cdc,update_type=dv",
                            "rows=810K,avg=150,cols=15,sync_mode=cdc,update_type=dv", "rows=620K,avg=170,cols=16,sync_mode=cdc,update_type=dv"], 6.41, 8, "v1.3.2"),
    ("postgres", "parquet", 1, ["rows=950K,avg=5246,max=9954,stored=2395,cols=16,partitions=9,at_once=1"], 3.55, 4.5, "v1.3.2"),
    ("oracle", "legacy", 2, [MOVES], 21.27, 22, "v1.3.2"),  # Java takes what it gets: 28.56 at a limit of 31.5
    ("oracle", "legacy", 1, [MOVES], 14.96, 17, "v1.3.2"),
    ("mysql", "parquet", 3, [STAYS], 7.65, 9.5, "v1.3.2"),
    ("mysql", "legacy", 3, [STAYS], 10.43, 14, "v1.3.2"),
    ("db2", "legacy", 4, [TICKETS], 4.74, 5.5, "v1.3.2"),
    ("db2", "arrow", 4, [TICKETS], 17.67, 21.5, "v1.3.2"),
    # finished in 5.5 as well: three tables of one chunk that did not need their most at the same moment
    ("postgres", "arrow", 3, ["rows=4.2M,avg=353,max=680,stored=329,cols=24,wide=10.4/8.1,texts=2.5,nulls=0.08,sync_mode=cdc,update_type=dv",
                              "rows=2.4M,avg=189,max=630,stored=169,cols=18,wide=6.2/5.6,texts=1.5,nulls=0.2,sync_mode=cdc,update_type=dv",
                              "rows=1.6M,avg=207,max=659,stored=194,cols=17,sync_mode=cdc,update_type=dv"], 5.41, 17, "v1.3.2"),
    ("mssql", "legacy", 2, [FREIGHT], 7.79, 9, "v1.3.2"),
    ("mssql", "arrow", 2, [FREIGHT], 14.55, 20.5, "v1.3.2"),
    ("mongodb", "parquet", 2, [FLOWERS], 3.03, 4, "v1.3.2"),
    ("mongodb", "legacy", 2, [FLOWERS], 4.14, 7.5, "v1.3.2"),
    ("postgres", "legacy", 3, [ADVERTS], 4.65, 6, "v1.3.2"),
    ("postgres", "arrow", 3, [ADVERTS], 8.68, 17, "v1.3.2"),
    ("s3", "legacy", 5, ["rows=34M,avg=327,max=451,cols=26,wide=3.2/1.5,texts=1.5"], 4, 5, "v1.3.2"),
    ("s3", "arrow", 5, ["rows=34M,avg=327,max=451,cols=26,wide=3.2/1.5,texts=1.5,nulls=0.23,ratio=0.118"], 8.09, 13.5, "v1.3.2"),
    ("kafka", "parquet", 8, [CELLS], 15.17, 17.5, "v1.3.2"),
    ("kafka", "legacy", 8, [CELLS], 17.27, 20, "v1.3.2"),
    ("mssql", "arrow", 1, [BINS + "pos"], 9.46, 11.5, "v1.3.2"),
    ("mssql", "legacy", 1, [BINS + "pos"], 7.04, 14.5, "v1.3.2"),
    ("mssql", "legacy", 1, [BINS + "eq"], 2, 3.5, "v1.3.2"),
]
# Postgres CDC keeps a writer open for each of its tables, and other tables load beside it on the other threads:
# threads, and tables that together need more than any of them alone on one thread
TOGETHER = [(1, CDC_10M, CDC_10M), (2, CDC_10M, ROW_1K + ",partitions=33")]
# a few large rows in a table of small ones cost no more than the 2 GB of a chunk can fill
FEW_BIG_ROWS = "rows=10M,avg=2K,max=100M"
# the second sync has a table or partitions more, so it never needs less
MONTHS, POS = "rows=5M,avg=900,cols=16,partitions=33", "rows=100M,avg=100,cols=7,update_type=pos"
KEPT = "rows=100M,avg=900,cols=16,sync_mode=incremental,state=yes,changes=5M"
WIDE_ROWS = "rows=100M,avg=2000,stored=2000,cols=200"
TWO = ["rows=4.2M,avg=1312,cols=20,partitions=36", "rows=1.6M,avg=161,cols=60,partitions=12"]
IN_FILES = "rows=120M,avg=2000,cols=6,partitions="
NEVER_LESS = [("arrow", 4, [IN_FILES + "8"], [IN_FILES + "37"]), ("legacy", 1, [POS], [POS, "rows=2K,avg=2M,cols=6,stored=2M"]), ("legacy", 2, [MONTHS], [MONTHS, ROW_100K]),
              ("legacy", 4, TWO, [*TWO, "rows=3.9M,avg=24K,cols=20,stored=24K"]),
              ("arrow", 1, [ROW_100K + ",partitions=4"], [ROW_100K + ",partitions=36"]),
              ("arrow", 2, [EVENTS + "ratio=0.05"], [EVENTS.replace("chunk_partitions=27,", "") + "ratio=0.05"]),
              ("arrow", 4, [KEPT] * 4, [KEPT] * 4 + ["rows=1000,avg=900,cols=16"]),
              ("legacy", 8, [WIDE_ROWS + ",ratio=0.2"], [WIDE_ROWS])]  # nobody measured how well they compress
# what only some sources or tables add: (source, threads, streams) that needs less than the second one
HEAP, DOCUMENTS = "rows=80G,avg=100,primary_key=no", "rows=9M,avg=970,stored=417"
ORDERS, SMALL = "rows=20M,avg=900,stored=900,partitions=12", "rows=5M,avg=200,cols=8,sync_mode=cdc,state=yes,changes=1000,update_type="
ADDS = [(("s3", 1, [ORDERS]), ("s3", 1, [ORDERS + ",file_rows=20M"])), (("postgres", 1, [ORDERS]), ("mongodb", 1, [ORDERS])),
        (("mongodb", 4, [DOCUMENTS]), ("mongodb", 8, [DOCUMENTS])),  # 9 million small documents are five chunks
        (("postgres", 1, [SMALL + "eq"] * 30), ("postgres", 1, [SMALL + "dv"] * 30)),
        (("postgres", 1, [CDC_10M.replace("=eq", "=append")]), ("postgres", 1, [CDC_10M])),  # every changed key
        (("kafka", 1, ["rows=1000,avg=100"]), ("kafka", 16, ["rows=1000,avg=100"])),
        (("mssql", 1, ["rows=80G,avg=100"]), ("mssql", 1, [HEAP])), (("mssql", 1, [HEAP]), ("mssql", 1, [HEAP] * 2)),
        (("mssql", 1, [ORDERS, "rows=8G,avg=100"]), ("mssql", 1, [ORDERS, "rows=8G,avg=100,primary_key=no"]))]  # beside the chunks of the other table
# tables that CDC holds open together: each of them alone needs the same in 1 and in 365 partitions, ten of them do not
TEN_TABLES = ["rows=50M,avg=1000,max=3K,cols=20,sync_mode=cdc,state=yes,changes=500K,partitions="] * 10
# four years by day, of which 2 GB hold 20: that has to help every writer
DAYS = "rows=500M,avg=300,cols=25,partitions=1460"
MANY = "rows=3M,avg=1290,partitions=33,cols="
# nobody gave the partitions of ten small topics: never less than for one partition, where one reader sends all of a topic as one file
SMALL_TOPIC = "rows=780K,avg=1000,cols=2"
# sample file, source, and the avg, max, cols, wide (in 10,000 rows), texts and nulls it has to give
SAMPLES = [(".jsonl", '{"a": "x\u2028y", "b": 10}\n\n{"a": "12345", "b": 10}\n', "postgres", (7, 7, 2, 1, 1, 0)),
           (".jsonl", '{"a": "12345", "b": 10}\n', "kafka", (24, 24, 2, 2, 0, 0)),
           (".csv", "a,b\n12345,10\n" + "x" * 200000 + ",10\n", "s3", (100006.5, 200004, 2, 1, 1, 0)),
           (".csv", "id,at,price\n1f0e-4a,2026-01-02 10:00:00,-1.5\n2c9b-7d,2026-01-03,2e-7\n", "postgres", (25.5, 30, 3, 3, 1, 0)),
           (".csv", "isbn,shop,at\n9783161484100,007,1\n9791234567896,012,2\n", "postgres", (17, 17, 3, 3, 2, 0)),  # codes are text
           (".CSV", "a,b\n1f0e,1\n,2\n2c9b,3\nnull,4\n,5\n", "postgres", (3.4, 5, 2, 1.4, 0.4, 0.3)),  # a is NULL in 3 of 5 rows
           # neighbours: a stays for 4 rows, or comes back 4 times between those of 4 others, and brings a new value every 4 rows. b brings none
           (".csv", "a,b\n" + "".join(f"{row // 4 + 10},{row % 2}\n" for row in range(100)), "postgres", (3, 3, 2, 0.25, 0, 0)),
           (".csv", "a,b\n" + "".join(f"{row // 20 * 5 + row % 5 + 10},{row % 2}\n" for row in range(100)), "postgres", (3, 3, 2, 0.25, 0, 0))]
# 60 columns that each fill every 20th row: their values are few, which an average of all columns does not show
SPARSE = "id," + ",".join(f"c{n}" for n in range(60)) + "\n" + "".join(f"{row}," + ",".join(str(row % 7) if row % 20 == n % 20 else "" for n in range(60)) + "\n" for row in range(1000))
# what a user can type or a database can answer: never an estimate
REJECTED = ["rows=-1,avg=100", "rows=0,avg=100", "rows=1,200,000,avg=100", "avg=100", "rows=1M,avg=100,update_type=upsert", "rows=1M,avg=100,size=3",
            "rows=1M,avg=100,state=true", "rows=1M,avg=100,stored=0", "rows=1M,avg=100,ratio=0", "rows=1M,avg=100K",
            "rows=1M,avg=100,primary_key=0", "rows=1M,avg=100,chunk_partitions=40", "rows=1M,avg=100,partitions=40,chunk_partitions=40/", "rows=1M,avg=100,nulls=1", "rows=1M,avg=100,wide=",
            "rows=1M,avg=100,ratio=5", "rows=1M,avg=100,changes=5M", "rows=1M,rows=2M,avg=100",
            "oracle: rows=1M,avg=5K", "db2: rows=1M,avg=5K", "mongodb: rows=1M,avg=100", "s3: rows=1M,avg=100,row_group=1M"]  # stored is needed
# B is billions for a count and bytes for a size
NUMBERS = [("rows", "2B", 2e9), ("rows", "120M", 120e6), ("avg", "850B", 850), ("max", "20KB", 20e3)]

# What the script reads of a release, as v1.3.2 has it, and what load_profile() makes of a later one that differs from it: writer,
# {text in its code: what it is there now}, {changed file: (lines, patch)}, (growth, room for what nobody could judge), sizes
CODE = {"protocol/root.go": '"destination-buffer-size", "", 10000, "', "constants/constants.go": "EffectiveParquetSize = SizeFromEnv(A, int64(256)*1024*1024*int64(8))\n"
        "MaxDestinationBatchBytes = SizeFromEnv(B, int64(64)*1024*1024) // 64 MB", "destination/parquet/config.go": "defaultMaxFileSizeMB     = 512\n",
        "destination/iceberg/arrow-writer/utils.go": "targetDataFileSize   = constants.SizeFromEnv(constants.C, int64(512*1024*1024))  // 512 MB",
        em.SIZES_IN_CODE["check_rows"][0]: '"write.parquet.row-group-check-max-record-count", "10");', em.MEMORY_TESTS[1]: "",
        em.MEMORY_TESTS[0]: '"legacy_normal_cdc": {BackfillMemoryLimitMiB: 2000, BackfillGoMiB: 450}, "legacy_toast_cdc": {BackfillGoMiB: 950}, "arrow_normal_cdc": {BackfillGoMiB: 1300}',
        em.TEST_SIZES: 'maxThreads   = 2\n"OLAKE_TEST_ICEBERG_FILE_MB":       32,'}
GO, ARROW, POM = "drivers/abstract/cdc.go", "destination/iceberg/arrow-writer/writer.go", em.ICEBERG_JAVA.replace("src/main/", "pom.xml")
NOT_CHECKED = (1, 1.25)
LATER_RELEASES = [
    ("legacy", {}, {}, (1, 1), {}),
    # code this sync does not run: of a test, another source and the other writer
    ("legacy", {}, {"drivers/abstract/cdc_test.go": (1, "+\tx := y"), "drivers/kafka/main.go": (1, "+\tx := y"), ARROW: (1, "+\tx := y")}, (1, 1), {}),
    ("arrow", {}, {ARROW: (1, "+\tx := y")}, NOT_CHECKED, {}),
    ("legacy", {}, {"go.mod": (9, "+github.com/x/y v1.22")}, (1, 1), {}),
    ("legacy", {}, {POM: (2, "+<iceberg.version>1.9</iceberg.version>")}, NOT_CHECKED, {}),
    # more than anybody reads, and a change GitHub does not show
    ("legacy", {}, {GO: (900, "+\tx := y\n" * 900)}, NOT_CHECKED, {}),
    ("legacy", {}, {GO: (9000, "")}, NOT_CHECKED, {}),
    # its memory tests allow more, or less
    ("legacy", {"2000": "3000"}, {}, (1.5, 1), {}),
    ("parquet", {"2000": "3000"}, {}, (1.5, 1), {}),
    ("arrow", {"2000": "3000", "1300": "1000"}, {}, (1, 1), {}),
    ("legacy", {"950": "1900"}, {}, (2, 1), {}),
    ("legacy", {"950": "1900", "int64(64)": "int64(128)"}, {}, (1, 1), {"batch_mb": 128}),  # the toast rows fill the larger batch
    # they cannot be compared, a size moved, or it is written in another way
    ("legacy", {"_FILE_MB": "_FILE_MB\": 64, \"OLAKE_TEST_BATCH_MB"}, {}, NOT_CHECKED, {}),
    ("arrow", {"arrow_normal": "go_normal"}, {}, NOT_CHECKED, {}),
    ("legacy", {"MaxDestinationBatchBytes": "Renamed", "= 512": "= 1024"}, {}, NOT_CHECKED, {"parquet_file_mb": 1024}),
    ("legacy", {"check-max-record-count": "check-max"}, {}, NOT_CHECKED, {}),
    ("legacy", {"int64(64)*1024*1024": "1 << 30", "950": "1900"}, {}, (2, 1.25), {}),  # what its tests allow more still counts
    ("arrow", {"int64(512*1024*1024)": "int64(512) << 20"}, {}, NOT_CHECKED, {})]
# a patch, and what is left of it for the agent to judge
PATCHES = [("@@ -8 +8 @@\n \tx := y\n-\t// a comment\n+\t// another one\n+\n+\t}\n+/* of\n+ * Java */\n+import java.util.List;\n+\t\"os/exec\"", []),
           ("-\tx := 4 // four\n+\tx := 4 // 4", []),
           ("+\tMaxDestinationBatchBytes = SizeFromEnv(B, int64(128)*1024*1024) // 128 MB", []),  # counted already
           ("-\tx := y\n+\tx := make(chan int, 64) // a queue", ["-x := y", "+x := make(chan int, 64)"]),
           ("-\tbuffer.Release()\n \tx := y\n+\t*rows = append(*rows, x)", ["-buffer.Release()", "+*rows = append(*rows, x)"]),
           ('+\turl := "https://x.io"', ['+url := "https://x.io"'])]
# arguments of estimate_memory.py, lines of its answer that have to be there, and that must not: on a tested release a test is only
# offered for a large limit, and never for a sync that only reads changes
OLDER = "an older release needs more"
CHANGES = ("each part alone", "if more rows change")
ANSWERS = [("--release=v99.0.0 --arrow --threads=4 --stream=rows=120M,avg=850,partitions=36",
            {"memory limit", "estimates", "test", "read", "lower with", "not measured"}, {OLDER}),
           ("--release=v1.3.2 --stream=rows=1M,avg=100", {"memory limit", "read"}, {"estimates", "test", "not measured", *CHANGES, OLDER}),
           # a test reads no changes: none when they need the most
           ("--release=v1.3.2 --threads=4 --stream=rows=1B,avg=1000,partitions=365,sync_mode=cdc,changes=200K", {"test", CHANGES[0]}, {"estimates", CHANGES[1]}),
           ("--release=v1.3.2 --threads=4 --stream=rows=1B,avg=1000,sync_mode=cdc,changes=30M", {CHANGES[0]}, {"test", CHANGES[1]}),
           ("--release=v1.3.2 --threads=4 --stream=rows=1B,avg=1000,sync_mode=cdc,state=yes --stream=rows=1B,avg=1000,partitions=365", {*CHANGES}, {"test"}),
           ("--release=v1.3.2 --arrow --threads=4 --stream=rows=120M,avg=850", {"memory limit", "test"}, {"estimates", OLDER}),
           (f"--release=v1.3.2 --arrow --stream={LOG_8K},sync_mode=cdc,state=yes,changes=1M", {"memory limit"}, {"test"}),
           ("--arrow --stream=" + ROW_100K, {"memory limit", OLDER}, {"estimates"}),
           ("--release=v1.3.2 --stream=rows=120M,avg=850,partitions=705", {"memory limit", "not measured"}, {"too low for Parquet files"}),
           ("--release=v1.3.2 --stream=rows=120M,avg=850,partitions=705,chunk_partitions=1,wide=2,texts=1,ratio=0.2", {"memory limit"}, {"not measured"}),
           # one column of JSON has no other columns to count
           ("--release=v1.3.2 --source=kafka --threads=6 --stream=rows=90M,avg=1000,cols=2,partitions=30,topic_partitions=6", {"memory limit"}, {"not measured"}),
           # either fact about the order of the rows is enough, and files without row groups need no row_group
           ("--release=v1.3.2 --source=oracle --stream=rows=120M,avg=850,partitions=705,at_once=1,wide=2,texts=1,ratio=0.2", {"memory limit"}, {"not measured"}),
           ("--release=v1.3.2 --source=s3 --stream=rows=1M,avg=100,row_group=0", {"memory limit"}, {"not measured", "too low for Parquet files"})]
# what a user says, and what a line of the answer makes of it: every number under its own name, and the fact to ask for
SAYS = [("--stream=name=orders,rows=120M,avg=850,max=20K,stored=900,ratio=0.3,cols=18,wide=9,texts=4,partitions=37,sync_mode=cdc,state=yes,changes=2M,update_type=pos", "read",
         "orders cdc with state, 120,000,000 rows of 850 bytes (largest 20,000, stored 900, ratio 0.3), 18 columns (a row brings 9 new values, 4 of them text), "
         "37 partitions in the destination (1 or all at the same moment, not measured), 2,000,000 changes, pos"),
        ("--destination=parquet --stream=name=logs,rows=5M,avg=300,partitions=12,state=yes", "read",
         "logs full_refresh with state, 5,000,000 rows of 300 bytes (largest 1,200, stored 300, ratio 0.4, not measured), 20 columns, "
         "12 partitions in the destination (1 or all at the same moment, not measured), 12 in a chunk, about 1 chunk(s) of up to 5,000,000 rows"),
        ("--source=kafka --threads=4 --stream=name=clicks,rows=12M,avg=1K,cols=2", "read",
         "clicks strict_cdc, 12,000,000 rows of 1,000 bytes (largest 4,000, stored 1,000, ratio 0.2 to 0.4, not measured), 2 columns (a row brings 1.4 new values, 1.2 of them text), "
         "no partitions in the destination (a guess: ask), 12,000,000 changes, append"),
        ("--source=mysql --stream=name=items,rows=1M,avg=100,cols=4,partitions=1,sync_mode=incremental,state=yes", "read",
         "items incremental with state, 1,000,000 rows of 100 bytes (largest 400, stored 100, ratio 0.2 to 0.4, not measured), 4 columns (a row brings 2.8 new values, 1.9 of them text), "
         "1 partitions in the destination, 10,000 changes (a guess: 1% of the rows), eq, files in S3"),
        ("--source=kafka --arrow --threads=4 --stream=rows=1B,avg=1K", "test", "scripts/measure_sync.py measures it in about 3 hours to 28 hours, --max-minutes=1668 lets it run that long"),
        ("--source=kafka --threads=4 --stream=name=clicks,rows=12M,avg=1K", "not measured", "clicks topic_partitions"),
        ("--threads=4 --stream=name=orders,rows=500M,avg=300,partitions=1460 --stream=name=orders,rows=5M,avg=300", "not measured", "orders wide, at_once"),
        ("--stream=name=t,rows=1M,avg=100,partitions=2,sync_mode=cdc,state=yes,changes=5,files_on_s3=no", "read",
         "t cdc with state, 1,000,000 rows of 100 bytes (largest 400, stored 100, ratio 0.2 to 0.4, not measured), 20 columns (a row brings 13.4 new values, 2.5 of them text), "
         "2 partitions in the destination (1 or all at the same moment, not measured), 5 changes, eq, files not in S3"),
        ("--destination=parquet --stream=name=t,rows=5M,avg=2000,cols=60,partitions=37,sync_mode=cdc,changes=5M", "not measured", "t at_once, ratio"),  # each alone does not help
        # in the order of time, with first months that can be small
        ("--arrow --stream=name=bills,rows=21.5M,avg=311,cols=30,wide=14.6/11.7,texts=6.5,partitions=60,at_once=1", "not measured", "bills chunk_partitions"),
        ("--source=s3 --stream=name=files,rows=12M,avg=1K", "too low for Parquet files", "files row_group is not given")]
# limits that an answer names for another run, and the arguments of that run, which has to give the same
BIG, CHANGED = "--stream=rows=120M,avg=850,cols=30,partitions=36", "--threads=4 --stream=rows=1B,avg=1000,sync_mode=cdc,state=yes"
CHANGED_TOO = "--stream=rows=200M,avg=1000,sync_mode=cdc,state=yes"
SAME = [("--arrow --threads=4 " + BIG, "lower with", "2 thread(s)", "--arrow --threads=2 " + BIG),
        ("--arrow --threads=4 " + BIG, "lower with", "Iceberg legacy writer", "--threads=4 " + BIG),
        (CHANGED, "if more rows change", "for 3 times", CHANGED + ",changes=30M"),
        ("--arrow --stream=" + ROW_100K, OLDER, "on v1.3.1", "--release=1.3.1 --arrow --stream=" + ROW_100K),
        (f"--arrow --threads=4 --stream={DAYS}", "lower with", "ever ", "--arrow --threads=4 --stream=rows=500M,avg=300,cols=25"),
        # 3 times the changes only for the table whose number is a guess
        (f"{CHANGED},changes=1M {CHANGED_TOO}", "if more rows change", "for 3 times", f"{CHANGED},changes=1M {CHANGED_TOO},changes=6M"),
        # and the threads that OLake starts when source.json does not say
        ("--arrow " + BIG, "lower with", "1 thread(s)", "--arrow --threads=1 " + BIG), ("--arrow " + BIG, "lower with", "Iceberg legacy writer", "--threads=3 " + BIG)]
# the messages of drivers/abstract/backfill.go that measure_sync.py follows a sync with: 4 chunks on 2 threads
LOG = ["Starting backfill for stream[orders] with 4 chunks", *(f"Thread[t]: created writer for chunk min[%!s(int64={n})] and max[%!s(int64={n + 1})] of stream shop.orders" for n in (1, 2)),
       *(f"finished chunk min[{n}] and max[{n + 1}] of stream shop.orders" for n in (1, 2))]
LOG_TEXTS = {"drivers/abstract/backfill.go": ("Starting backfill for stream[%s] with %d chunks", "created writer for chunk min[%s] and max[%s] of stream %s",
                                              "finished chunk min[%v] and max[%v] of stream %s"),
             "utils/logger/logger.go": ('"Synced Records":',)}  # in stats.json, for Kafka
# a table is measured once both threads were on it and read what they had open then, and an empty one at once
PROGRESS = [(LOG[:4], (0, 1, 4)), (LOG, (1, 2, 4)), ([LOG[0], LOG[1], LOG[3], LOG[2], LOG[4]], (0, 2, 4)),
            (["Table shop.order lines is empty, skipping chunking"], (1, 0, 0)), (["Collection is empty, nothing to backfill"], (1, 0, 0))]
SMALL_SYNC = {"source.json": {"max_threads": 2, "password": "x"}, "destination.json": {"type": "PARQUET"},
              "streams.json": {"selected_streams": {"shop": [{"stream_name": "orders"}]}}}
# how a test sync of 28 GB ends: is it running, its exit code, was it killed, at each look; its log; GB that docker stats showed; what it prints
RUNNING, KILLED = (True, 0, False), "KILLED at 28 GB"
WROTE, ENOUGH = ("\n".join([*lines, "writer for orders_v2" + ms.SUFFIX]) for lines in (LOG[:4], LOG))
ENDS = [([RUNNING, (False, 0, False)], WROTE, 10, "limit from the test: 12.5 GB"),
        ([RUNNING, (False, 0, False)], WROTE, 0, "docker stats showed no memory.*Keep the limit from before"),
        ([RUNNING, (False, 0, False)], LOG[0], 10, "nothing was read"),
        ([RUNNING, (False, 1, False)], WROTE + "\nno route to host", 10, "the sync failed, see .*: no route to host"),
        ([RUNNING, (False, 137, False)], WROTE, 10, KILLED),
        ([(True, 0, True), (True, 0, True), None], WROTE, 10, KILLED),  # Java alone was killed, and OLake waits on
        ([RUNNING, RUNNING, None], WROTE + "\njava.lang.OutOfMemoryError", 10, KILLED),
        ([RUNNING, None], WROTE, 10, "docker inspect failed"),
        ([RUNNING, (False, 137, False)], ENOUGH, 10, "stopped after 2 of 4 chunks(.|\n)*limit from the test"),  # by docker stop
        ([RUNNING] * 400, LOG[0], 10, "stopped after 60 min, before every table.*Keep the limit from before"),
        ([RUNNING, (False, 0, False)], WROTE, 10, "1,200 messages read\nlimit from the test", "kafka")]


def limit(source, writer, threads, streams, release="v1.3.2"):
    em.PROFILE.update({**PROFILE, **RELEASE_SIZES[release]})
    return em.limit(source, writer, threads, [em.parse_stream(s, source) for s in streams])


def check_measured():
    for *sync, needs, finished, release in RUNS:
        got = limit(*sync, release)
        if got <= needs or got > 2.5 * (finished or got):
            yield f"{sync}: limit {got:g} GB, needs {needs}, finished in {finished}"


def check_formulas():
    for threads, *tables in TOGETHER:
        if limit("postgres", "legacy", threads, tables) <= max(limit("postgres", "legacy", 1, [table]) for table in tables):
            yield f"no more than one of them alone: {tables}"
    if limit("postgres", "legacy", 1, [FEW_BIG_ROWS]) > 25:
        yield f"too much: {FEW_BIG_ROWS}"
    if limit("kafka", "arrow", 8, [SMALL_TOPIC] * 10) < limit("kafka", "arrow", 8, [SMALL_TOPIC + ",topic_partitions=1"] * 10):
        yield f"topic_partitions left out needs less than 1: {SMALL_TOPIC}"
    for (less, *less_of), (more, *more_of) in ADDS:
        if limit(less, "arrow", *less_of) >= limit(more, "arrow", *more_of):
            yield f"{more} {more_of} needs no more than {less} {less_of}"
    for writer, threads, less, more in NEVER_LESS:
        if limit("postgres", writer, threads, more) < limit("postgres", writer, threads, less):
            yield f"{writer}, {threads} threads: {more} needs less than {less}"
    if limit("postgres", "legacy", 4, [s + "365" for s in TEN_TABLES]) <= 2 * limit("postgres", "legacy", 4, [s + "1" for s in TEN_TABLES]):
        yield f"partitions do not count: {TEN_TABLES[0]}"
    for writer in ("legacy", "arrow", "parquet"):
        for in_order in (",chunk_partitions=20", ",at_once=1"):
            if limit("postgres", writer, 4, [DAYS + in_order]) >= limit("postgres", writer, 4, [DAYS]):
                yield f"{writer}: rows in the order of time need as much as in any order: {DAYS}{in_order}"
        if limit("postgres", writer, 4, [DAYS]) != max(limit("postgres", writer, 4, [f"{DAYS},at_once={count}"]) for count in (1, 1460)):
            yield f"{writer}: at_once left out is not the worse of 1 and all: {DAYS}"
        if limit("postgres", writer, 4, [DAYS + ",chunk_partitions=20,at_once=1"]) > limit("postgres", writer, 4, [DAYS + ",chunk_partitions=20/20/20/20,at_once=1"]):
            yield f"{writer}: one count of chunk_partitions stands for more than its chunk: {DAYS}"
    # the same row in more columns has more values to remember
    if not limit("postgres", "legacy", 1, [MANY + "80"]) <= limit("postgres", "legacy", 1, [MANY + "150"]) <= limit("postgres", "legacy", 1, [MANY + "200"]):
        yield f"more columns need less: {MANY}"
    if limit("postgres", "legacy", 1, [CDC_10M + ",files_on_s3=no"]) <= limit("postgres", "legacy", 1, [CDC_10M]):
        yield f"changed rows need no more outside S3: {CDC_10M}"


def check_input():
    for suffix, text, source, want in SAMPLES:
        with tempfile.NamedTemporaryFile("w", suffix=suffix, encoding="utf-8") as f:
            f.write(text)
            f.flush()
            got = em.from_sample(f.name, source)
            got["wide"], got["many_rows"] = got["wide"]
            by_key = em.parse_stream(f"rows=1000,stored=100,sample={f.name}", source)
        if want != tuple(round(got[key], 3) for key in ("avg", "max", "cols", "wide", "texts", "nulls")):
            yield f"sample {text[:40]!r} for {source} read as {got}"
        if (by_key["avg"], by_key["ratio"]) != (got["avg"], got["ratio"]):
            yield f"sample= gives {by_key}"
    with tempfile.NamedTemporaryFile("w", suffix=".csv") as f:
        f.write(SPARSE)
        f.flush()
        rows = f"rows=30M,partitions=8,at_once=8,sample={f.name}"
        if limit("s3", "arrow", 2, [rows]) >= limit("s3", "arrow", 2, [f"{rows},cols=61,wide=4,nulls=0.95"]):
            yield "the columns of a sample do not count one by one"
    with tempfile.NamedTemporaryFile("w", suffix=".csv") as f:
        f.write("a;b\n1;2\n")
        f.flush()
        try:
            yield f"columns separated by ; read as {em.from_sample(f.name, 'postgres')}"
        except ValueError:
            pass
    for text in REJECTED:
        source, _, stream = text.rpartition(": ")
        try:
            em.parse_stream(stream, source or "postgres")
            yield f"accepted: {text}"
        except ValueError:
            pass
    for key, text, want in NUMBERS:
        if em.number(key, text) != want:
            yield f"{key}={text} read as {em.number(key, text)}"


def compared(changed):
    """What GitHub answers for {changed file: (lines, patch)}."""
    files = [{"filename": name, "changes": lines, "patch": patch} for name, (lines, patch) in changed.items()]
    return mock.patch.object(em.urllib.request, "urlopen", lambda *_, **__: io.StringIO(json.dumps({"status": "ahead", "files": files})))


def check_changed_code():
    """What is left of a patch, and that a copy the agent finds in it raises the limit of each writer, and none does not."""
    for patch, want in PATCHES:
        with compared({GO: (9, patch)}):
            got = em.changed_code("v99.0.0", "postgres", "legacy")
        if got != (want and [GO, *want]):
            yield f"changed code of {patch!r}: {got}"
    for writer in ("legacy", "arrow", "parquet"):
        streams = [em.parse_stream("rows=100M,avg=1000", "postgres")]
        limits = []
        for copies in (0, 3):  # one can be lost in the steps of 0.5 GB
            with mock.patch.dict(em.PROFILE, PROFILE), mock.patch.object(em, "code", lambda _, path: CODE[path]), mock.patch.multiple(em, NEWEST="v1.3.2", TESTED={"v1.3.2": {}}), \
                    compared({GO: (1, "+\tx := y")}):
                _, sizes, unseen, code = em.load_profile("v99.0.0", "postgres", writer, copies)
                em.PROFILE.update(sizes)
                limits.append(em.limit("postgres", writer, 4, streams))
            if (unseen, code) != (1, []):
                yield f"{writer}: changed code with {copies} copies more: {unseen}, {code}"
        with mock.patch.dict(em.PROFILE, PROFILE):
            tested = em.limit("postgres", writer, 4, streams)
        if limits[0] != tested or limits[1] <= tested:
            yield f"{writer}: {tested} GB, with changed code that keeps 0 and 3 copies more {limits}"


def check_later_releases():
    for writer, edits, changed, want, sizes in LATER_RELEASES:
        def code(release, path):
            text = CODE[path]
            for old, new in edits.items() if release != em.NEWEST else ():
                text = text.replace(old, new)
            return text
        with mock.patch.dict(em.PROFILE, PROFILE), mock.patch.object(em, "code", code), mock.patch.multiple(em, NEWEST="v1.3.2", TESTED={"v1.3.2": {}}), compared(changed):
            text, got, unseen, _ = em.load_profile("v99.0.0", "postgres", writer)
        if (got["growth"], unseen) != want or {**PROFILE, **got} != {**PROFILE, "growth": want[0], **sizes} or (want[1] == 1.25) != ("NOT CHECKED" in text):
            yield f"release with {edits or changed}: {text}, {got}, {unseen}"
    with mock.patch.dict(em.PROFILE, PROFILE), mock.patch.object(em, "code", side_effect=OSError("no network")):  # one before the tested ones needs what the oldest of them does
        if em.load_profile("v1.2.0", "postgres", "legacy")[1]["batch_mb"] != 1024:
            yield "v1.2.0 is taken for the newest release when its code cannot be read"
    try:
        yield f"an estimate for v0.9.0: {em.load_profile('v0.9.0', 'postgres', 'legacy')}"
    except SystemExit:
        pass


def answer(arguments):
    """{line: its text} of estimate_memory.py, on a tag that cannot be read or on a tested release."""
    latest = mock.MagicMock()
    latest.return_value.__enter__.return_value.geturl.return_value = "https://github.com/x/releases/tag/v1.3.2"
    with mock.patch.dict(em.PROFILE, PROFILE), mock.patch.object(em, "code", side_effect=OSError("no network")), mock.patch.object(em.urllib.request, "urlopen", latest), \
            mock.patch.object(sys, "argv", ["", "--source=postgres", "--destination=iceberg", *arguments.split()]), contextlib.redirect_stdout(io.StringIO()) as out:
        em.main()
    return dict(line.split(": ", 1) for line in out.getvalue().splitlines() if ": " in line)


def check_answer():
    """The lines SKILL.md tells the agent to read, and that their numbers are those of the user and of the runs they stand for."""
    for arguments, line, want in SAYS:
        if (got := answer(arguments).get(line)) != want:
            yield f"{arguments}: {line}: {got}"
    for arguments, line, label, other in SAME:
        named = [re.findall(r"[\d.]+(?= GB)", part) for part in answer(arguments).get(line, "").split(", ") if label in part]
        gives = [answer(other)["memory limit"].split()[0]]
        if named != [gives]:
            yield f"{arguments}: {line}, {label}: {named}, and that run gives {gives}"
    parquet = "--destination=parquet --stream=rows=120M,avg=850,ratio=1"
    for flag in ("--max-file-size-mb=2048", "--destination-buffer-size=100000"):
        plain, larger = answer(parquet), answer(f"{flag} {parquet}")
        if float(larger["memory limit"].split()[0]) <= float(plain["memory limit"].split()[0]):
            yield f"{flag} does not count: {plain}, {larger}"
    for arguments, want, unwanted in ANSWERS:
        printed = answer(arguments)
        if f"--memory={float(printed['memory limit'].split()[0]) * 1000:.0f}m" not in printed["memory limit"]:
            yield f"{arguments}: the options do not fit the limit: {printed}"
        if want - printed.keys() or unwanted & printed.keys():
            yield f"{arguments}: {want - printed.keys()} not printed, {unwanted & printed.keys()} printed"
        elif CHANGES[0] in printed and arguments.count("--stream") == 1 and max(map(float, re.findall(r"([\d.]+) GB", printed[CHANGES[0]]))) != float(printed["memory limit"].split()[0]):
            yield f"{arguments}: the larger part is not the limit: {printed}"
        elif {CHANGES[0], "test"} <= printed.keys() and f"add {printed[CHANGES[0]].split()[-2]} GB" not in printed["test"]:
            yield f"{arguments}: the test does not say what the changes need: {printed}"
        elif "estimates" in printed:
            estimates = [float(text.split()[-1]) for text in printed["estimates"].split(" GB")[:-1]]
            if not 1.2 * estimates[0] <= estimates[-1] == float(printed["memory limit"].split()[0]):
                yield f"the limit is not the last estimate, with a quarter more: {printed}"


def write(folder, files):
    for name, content in files.items():
        (Path(folder) / name).write_text(json.dumps(content))


def check_test_sync():
    """It writes to tables of its own and moves neither the slot nor the consumer group of the job."""
    own = "_memtest_1766000000"  # Kafka: a new group and new tables for every test
    table = {"name": "orders", "namespace": "shop", "sync_mode": "cdc", "destination_table": "orders_v2"}
    selected = {"selected_streams": {"shop": [{"stream_name": "orders"}, {"stream_name": "items", "destination_table": "lines"}]}}
    for kafka, catalogs in ((False, {"streams.json": {**selected, "streams": [{"stream": table}]}}),
                            (True, {"selected_streams.json": selected, "available_streams.json": {"streams": [{"stream": table}]}})):
        files = {"source.json": {"password": "${PW}", "update_method": {"replication_slot": "s"}, "consumer_group_id": "job"},
                 "destination.json": {"type": "ICEBERG", "writer": {"arrow_writes": True}}, **catalogs}
        with tempfile.TemporaryDirectory() as config, tempfile.TemporaryDirectory() as folder:
            write(config, files)
            with mock.patch.object(ms.time, "time", lambda: 1766000000.5):
                *found, _ = ms.test_configs(Path(config), Path(folder), {"PW": "x"}, kafka)
            written = {name: json.loads((Path(folder) / name).read_text()) for name in files}
        source = written.pop("source.json")
        streams = [s for name in catalogs for s in written[name].get("selected_streams", {}).get("shop", [])]
        streams += [entry["stream"] for name in catalogs for entry in written[name].get("streams", [])]
        if ([s["destination_table"] for s in streams] != [name + own * kafka + ms.SUFFIX for name in ("orders_v2", "lines", "orders_v2")]
                or {s["sync_mode"] for s in streams} != {"strict_cdc" if kafka else "full_refresh"}
                or found != [3, {"shop.orders", "shop.items"}, True] or "update_method" in source or source["password"] != "x" or source["consumer_group_id"] != "job" + own * kafka):
            yield f"the test sync would run with {found}, {source}, {written}"
    missing = set()
    if (ms.fill({"hosts": ["${PW}:1", "${GONE}"]}, {"PW": "x"}, missing), missing) != ({"hosts": ["x:1", ""]}, {"GONE"}):
        yield f"secrets: {missing} are missing"
    for lines, want in PROGRESS:
        got = ms.progress("\n".join(lines), 2, {"shop.orders", "shop.order lines"})
        if got != want:
            yield f"progress {got}, not {want}"
    options = ms.options_for(14, "--memory=28000m --network olake")
    if options != "--memory=14000m --network olake":
        yield f"options for 14 GB: {options}"


def run_test(config, source="postgres", release="v1.3.2"):
    """All that measure_sync.py prints for a test of 28 GB, its last words too."""
    write(config, SMALL_SYNC)
    with mock.patch.object(sys, "argv", ["", f"--source={source}", f"--release={release}", f"--config={config}", "--docker-options=--memory=28000m"]), \
            contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
        try:
            ms.main()
        except SystemExit as stop:
            print(stop)
    return out.getvalue()


def check_test_end():
    """No limit from a sync that says nothing about it, and it leaves no container, no filled config and no test table behind."""
    for states, log, gb, want, *source in ENDS:
        looks, calls, clock = iter(states), [], iter(range(0, 10**6, 20))

        def docker(*args):
            calls.append(args)
            state = next(looks, states[-1]) if args[0] == "inspect" else ()
            if "--name" in args:  # OLake writes it into the folder it gets
                (Path(config) / f".{args[args.index('--name') + 1]}/stats.json").write_text('{"Synced Records": 1200}')
            begin, _, rest = log.partition("\n")  # OLake writes to both
            answer = {"info": "64000000000" if gb else "", "logs": begin + "\n", "inspect": state and json.dumps(dict(zip(("running", "code", "killed"), state)))}
            return CompletedProcess(args, state is None, answer.get(args[0]) or "", rest if args[0] == "logs" else "")
        thread = lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args), is_alive=lambda: True)
        with tempfile.TemporaryDirectory() as config, mock.patch.multiple(
                ms, docker=docker, signal=mock.Mock(), shutil=mock.Mock(wraps=ms.shutil, which=lambda _: "docker"), threading=SimpleNamespace(Thread=thread),
                time=SimpleNamespace(time=lambda: next(clock), sleep=lambda _: None), watch_memory=lambda _, peak: peak.append(peak.pop(0) or gb * 1e9)):
            old = Path(config) / ".olake-memory-test.old"
            old.mkdir()
            printed = run_test(config, *source)
            left = [path.name for path in Path(config).glob(".olake*")]
        started = next(call[call.index("--name") + 1] for call in calls if "--name" in call)
        runs = [call for call in calls if call[0] == "run"]
        if any(f"{Path(config).resolve()}/.{started}:/mnt/config" not in call for call in runs) or not {"--memory=28000m", "--memory-swap=28000m", "TELEMETRY_DISABLED"} <= set(runs[0]):
            yield f"a test sync runs with the configs of the job, without its limit, or with telemetry always off: {runs}"
        cleared = any("clear-destination" in call for call in calls)
        if not re.search(want, printed) or ("limit from the test" in printed) != ("limit from the test" in want):
            yield f"a test sync that ends with {states[-1]}, {gb} GB: {printed}"
        if left or not {("rm", "-f", old.name[1:]), ("rm", "-f", started)} <= set(calls) or cleared != (ms.SUFFIX in log):
            yield f"a test sync that ends with {states[-1]} leaves {left}, {calls[-3:]}"


def check_measuring():
    """The peak that the limit from the test is made of. No test on a release that would write to the real tables, or with more memory than Docker has."""
    peak, lines = [0.0], ["\x1b[H512MiB / 27.3GiB", "1.5GiB / 27.3GiB", "0B / 0B", "900MiB / 27.3GiB"]
    with mock.patch.object(ms.subprocess, "Popen", lambda *_, **__: SimpleNamespace(stdout=lines)):
        ms.watch_memory("test", peak)
    if peak != [1.5 * 2**30]:
        yield f"docker stats {lines} read as a peak of {peak}"
    # Docker has 16 GB here
    with tempfile.TemporaryDirectory() as config, mock.patch.multiple(ms, docker=lambda *_: SimpleNamespace(stdout="16000000000"), signal=mock.Mock(),
                                                                      shutil=mock.Mock(wraps=ms.shutil, which=lambda _: "docker")):
        for release, want in (("v0.2.9", "v0.3.0 or newer"), ("v1.3.2", "--docker-options=--memory=13000m")):
            printed = run_test(config, release=release)
            if want not in printed:
                yield f"a test sync with {release} on a small machine: {printed}"


def check_code():
    """TESTED against the code of its releases, and that the scripts still find in the staging branch what they look for."""
    try:
        for release, different in em.TESTED.items():
            # 100 rows is what Iceberg does by itself, so the code of these releases does not have it
            sizes = {key: em.size_in_code(release, key) for key in em.SIZES_IN_CODE if (key, different.get(key)) != ("check_rows", 100)}
            if any({**PROFILE, **different}[key] != size for key, size in sizes.items()):
                yield f"TESTED says {different} for {release}, its code {sizes}"
        gone = {case for _, case, _ in em.memory_tests(em.NEWEST).keys() - em.memory_tests("staging").keys()}
        if gone:
            yield f"staging of olake-go: no memory tests {sorted(gone)} to compare with"
        for path, texts in LOG_TEXTS.items():
            code = em.code("staging", path)
            yield from (f"staging of olake-go: {path} does not write {text!r} any more, which measure_sync.py reads" for text in texts if text not in code)
        sizes = {key: em.size_in_code("staging", key) for key in em.SIZES_IN_CODE}
        print("staging:", sizes, {kind: round(em.growth("staging", kind, True), 2) for kind in ("legacy", "arrow", "parquet")})
    except (OSError, ValueError) as error:
        if getattr(error, "code", 0) == 429 or getattr(error, "code", 0) >= 500:  # GitHub is busy, which it often is for CI: the next run looks again
            print(f"olake-go not checked: {error}")
        else:
            yield f"olake-go: {error}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", action="store_true", help="also check what the scripts read of olake-go: its tested releases and the staging branch, the next one")
    args = parser.parse_args()
    problems = [*check_measured(), *check_formulas(), *check_input(), *check_later_releases(), *check_changed_code(), *check_answer(), *check_test_sync(), *check_test_end(), *check_measuring()]
    if args.staging:
        problems += check_code()
    print("\n".join(problems) or f"OK: {len(RUNS)} measurements, {len(LATER_RELEASES)} later releases, {len(REJECTED)} rejected inputs")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
