#!/usr/bin/env python3
"""Measure what a backfill, or a Kafka sync, needs and print a limit from it. Needs Docker and Python 3.9 or newer.

  python3 measure_sync.py --config <CONFIG_DIR> --source postgres --release v1.4.0 \\
      --docker-options="--memory=28000m -e GOMEMLIMIT=1175MiB -e JAVA_TOOL_OPTIONS=-Xmx22049m"

It runs the selected tables of CONFIG_DIR once more as `full_refresh` into tables of their own, named <table>_olake_memory_test,
until every table had all threads on it at one moment, or to the end, and drops these tables. A table is read from its first
rows: with --whole nothing is left out, for tables whose newer rows are larger or spread over more partitions. Kafka topics are
read from their first message to the last one of now, in a new consumer group and into <table>_memtest_<TIME>_olake_memory_test.
Configs, state, real tables and the offsets of the job stay as they are, and replication slots are not used. The files of dropped
Iceberg tables stay in the storage: the script prints their folders. The log of the test stays in CONFIG_DIR as memory_test.log.
One test at a time per CONFIG_DIR.
CONFIG_DIR: source.json, destination.json, and selected_streams.json with available_streams.json, or streams.json.
--docker-options: the options estimate_memory.py printed, and what the sync needs beside its configs: --network, -v, or -e NAME
for a variable of this shell. HOME is /tmp in the container, so ~/.aws belongs in /tmp/.aws.
"""
import argparse, json, math, os, re, shlex, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path

from estimate_memory import GB, MB, SOURCES, in_steps

SUFFIX = "_olake_memory_test"
UNITS = {"KiB": 2**10, "MiB": 2**20, "GiB": 2**30, "TiB": 2**40, "B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}


def fill(value, secrets, missing):
    """${NAME} in a config is a secret: from the --secrets file, else from the environment."""
    def secret(match):
        if not secrets.get(match[1]):
            missing.add(match[1])
        return secrets.get(match[1], "")

    if isinstance(value, dict):
        return {key: fill(item, secrets, missing) for key, item in value.items()}
    if isinstance(value, list):
        return [fill(item, secrets, missing) for item in value]
    return re.sub(r"\$\{([A-Za-z_]\w*)\}", secret, value) if isinstance(value, str) else value


def read_config(path):
    try:
        content = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        sys.exit(f"{path}: {error}")
    if not isinstance(content, dict):
        sys.exit(f"{path} is encrypted: the test needs it in plain text")
    return content


def test_configs(config, folder, secrets, kafka):
    """Write the configs of the test into folder. Returns (threads, {table}, is it Iceberg, with the arrow writer, options for the catalog)."""
    missing = set()
    source, destination = (fill(read_config(config / name), secrets, missing) for name in ("source.json", "destination.json"))
    if missing:
        sys.exit(f"set {', '.join(sorted(missing))} in the environment or in the --secrets file")
    source.pop("update_method", None)  # full_refresh needs no replication slot or binlog, and must not move one
    # A Kafka table belongs to the consumer group that wrote it, and the group goes on where it ended: both are new for every test
    own = f"_memtest_{int(time.time())}" if kafka else ""
    if source.get("consumer_group_id"):  # OLake removes all members of its group at the start: never the group of the real job
        source["consumer_group_id"] += own  # without SUFFIX: the log names the group, see clean_up()
    mode = "strict_cdc" if kafka else "full_refresh"
    files = {"--available-streams": "available_streams.json", "--selected-streams": "selected_streams.json"}
    if not (config / "selected_streams.json").exists():
        files = {"--catalog": "streams.json"}
    catalogs = {name: read_config(config / name) for name in files.values()}
    names = {}  # table: its name in the destination
    for catalog in catalogs.values():
        for entry in catalog.get("streams", []):
            stream = entry["stream"]
            table = stream.get("destination_table") or stream["name"]
            names[stream.get("namespace", ""), stream["name"]] = table
            stream.update(sync_mode=mode, destination_table=table + own + SUFFIX)
    tables = set()
    for catalog in catalogs.values():
        for namespace, streams in catalog.get("selected_streams", {}).items():
            for stream in streams:
                table = stream.get("destination_table") or names.get((namespace, stream["stream_name"]), stream["stream_name"])
                stream.update(sync_mode=mode, destination_table=table + own + SUFFIX)
                tables.add(f"{namespace}.{stream['stream_name']}")
    if not tables:
        sys.exit("no table is selected in the config")
    for name, content in {"source.json": source, "destination.json": destination, **catalogs}.items():
        (folder / name).write_text(json.dumps(content))
    iceberg = destination.get("type", "").upper() == "ICEBERG"
    arrow = iceberg and bool(destination["writer"].get("arrow_writes"))
    options = [part for option, name in files.items() for part in (option, f"/mnt/config/{name}")]
    return source.get("max_threads") or 3, tables, iceberg, arrow, options


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True)


def log_of(container):
    output = docker("logs", container)
    return output.stdout + output.stderr


def state_of(container):
    """Is it running, its exit code, and whether the kernel killed something in it for memory: Java alone can go, and OLake waits on."""
    state = docker("inspect", "-f", '{"running":{{.State.Running}},"code":{{.State.ExitCode}},"killed":{{.State.OOMKilled}}}', container)
    if state.returncode:
        sys.exit(f"docker inspect failed, so nothing was measured: {state.stderr.strip()[-500:]}")
    return json.loads(state.stdout)


def watch_memory(container, peak):
    """Keep the largest memory of the container that is not page cache, looked at about once a second."""
    stats = subprocess.Popen(["docker", "stats", "--format", "{{.MemUsage}}", container], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    for line in stats.stdout:
        used = re.search(r"([\d.]+)([KMGT]iB|[kMG]?B) /", line)
        if used:
            peak[0] = max(peak[0], float(used[1]) * UNITS[used[2]])


def messages_read(folder):
    """What a Kafka sync has read so far, from the file that OLake writes every 2 seconds."""
    stats = folder / "stats.json"
    synced = re.search(r'"Synced Records": ?(\d+)', stats.read_text()) if stats.exists() else None
    return int(synced[1]) if synced else 0


def progress(log, threads, tables):
    """(how many of the tables need no more watching, chunks read, chunks in all). A table needs none once it was read to its end, or
    had all threads on it at one moment and these chunks read. OLake spreads its threads over the tables, so the last large one gets
    all of them only near the end of the sync. Two tables of the same name in two schemas: the smaller one counts at its end only
    with all threads on it, as the log gives the number of chunks without the schema."""
    log = re.sub(r"%!s\((?:\w+=)?(.*?)\)", r"\1", log)  # one of the two messages prints numbers as %!s(int64=4)
    counts, now_open, together, read = {}, {}, {}, {}
    done = set(re.findall(r"(?:Table |partitions are empty for stream\[)(.+?)(?: is empty|\]), skipping", log))
    for name, count in re.findall(r"Starting backfill for stream\[(.+?)\] with (\d+) chunks", log):
        counts.setdefault(name, []).append(int(count))  # two schemas can have a table of the same name
    for event, chunk, table in re.findall(r"(created writer for|finished) chunk (min\[.*\] and max\[.*\]) of stream (.+)", log):
        is_open, is_read = now_open.setdefault(table, set()), read.setdefault(table, set())
        chunks = max(counts.get(table.split(".", 1)[-1], [math.inf]))
        if event == "finished":
            is_open.discard(chunk)
            is_read.add(chunk)
            if len(is_read) >= chunks or table in together and together[table] <= is_read:
                done.add(table)
        else:
            is_open.add(chunk)
            if len(is_open) >= threads:
                together.setdefault(table, set(is_open))
    measured = len(done & tables) + log.count("Collection is empty, nothing to backfill")  # MongoDB does not name it
    return measured, sum(map(len, read.values())), sum(map(sum, counts.values()))


def options_for(limit, options, old_limit, arrow):
    """The docker options with another limit in GB. A lower one lowers GOMEMLIMIT and -Xmx together as much. The larger of them gives
    way: the smaller is all that Go beside Java, or Java beside Go, needs. With the arrow writer -Xmx stays, up to two thirds of
    both: Java needs it only when all threads send a file at the same moment, which a test does not always see."""
    options = re.sub(r"--memory=\d+m", f"--memory={limit * 1000:.0f}m", options)
    caps = sorted(((int(size), name) for name, size in re.findall(r"(GOMEMLIMIT=|-Xmx)(\d+)", options)),
                  key=lambda cap: (not (arrow and cap[1] == "-Xmx"), cap))
    if limit >= old_limit or not caps:
        return options
    left = sum(size for size, _ in caps) * limit / old_limit
    share = 2 / 3 if arrow and len(caps) > 1 else 1 / len(caps)
    for size, name in caps:
        size = min(size, left * share)
        left, share = left - size, 1
        options = re.sub(rf"{name}\d+", f"{name}{size:.0f}", options)
    return options


def clean_up(container, run, options, clear, iceberg, log_file):
    """Remove the container and drop the test tables. Returns the log of the sync."""
    output = docker("logs", container)
    log = output.stdout + output.stderr
    docker("rm", "-f", container)
    dropped = ""
    if output.returncode:  # Docker is gone, the container is, or a signal came before it started
        print(f"{output.stderr.strip()[-500:]}: remove the container {container} and drop the tables named *{SUFFIX} yourself, if there are any")
    elif SUFFIX not in log:  # its writers name their table: proof that the sync wrote to the test tables, before anything is deleted
        print("no test table was written")
    else:
        cleared = docker("run", "--rm", *run, *(part for part in options if not part.startswith("--memory")), *clear)
        dropped = cleared.stdout + cleared.stderr
        print(f"test tables not dropped, see {log_file}: drop the tables named *{SUFFIX} yourself" if cleared.returncode else "test tables dropped")
        if iceberg:
            print(f"the files of Iceberg test tables stay in the storage: delete the folders *{SUFFIX} of the destination")
    try:
        log_file.write_text(log + dropped)
    except OSError as error:  # a full disk does not cost the result
        print(f"no log of the test: {error}")
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--source", required=True, choices=SOURCES)
    parser.add_argument("--release", required=True, help="image tag, for example v1.4.0")
    parser.add_argument("--docker-options", required=True, help='written with =, as --docker-options="--memory=4000m"')
    parser.add_argument("--secrets", type=Path, help="KEY=VALUE lines for the ${KEY} in the configs")
    parser.add_argument("--whole", action="store_true", help="read all tables to their end")
    parser.add_argument("--max-minutes", type=float, default=60, help="stop after this time in any case (60)")
    args = parser.parse_args()
    options = [part for part in shlex.split(args.docker_options) if part != "--rm"]  # it takes the log and the exit code away
    told = re.search(r"--memory=(\d+)m", args.docker_options)
    if not told:
        parser.error("--docker-options needs --memory=<MB>m from estimate_memory.py")
    if re.match(r"v?0\.[0-2]\.", args.release):
        parser.error("needs OLake v0.3.0 or newer: before, the test would write to the real tables")
    config = args.config.resolve()
    if not config.is_dir():
        parser.error(f"no folder {config}")
    if args.secrets and not args.secrets.exists():
        parser.error(f"no file {args.secrets}")
    secrets = dict(os.environ)
    for line in args.secrets.read_text().splitlines() if args.secrets else ():
        key, equals, value = line.partition("=")
        if equals and not line.startswith("#"):
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":  # one pair of outer quotes, as in run_sync.sh
                value = value[1:-1]
            secrets[key.strip()] = value
    limit = int(told[1]) / 1000
    if not shutil.which("docker"):
        sys.exit("docker is not installed")
    kafka = args.source == "kafka"
    for old in config.glob(".olake-memory-test.*"):  # left by a test that was killed with kill -9. Never run two on one folder
        print(f"an earlier test did not end: look for tables named *{SUFFIX} after this one")
        docker("rm", "-f", old.name[1:])
        shutil.rmtree(old, ignore_errors=True)
    folder = Path(tempfile.mkdtemp(prefix=".olake-memory-test.", dir=config))  # mode 700: it holds the filled configs
    name = folder.name[1:]
    container = log = stopped = ""
    stops = signal.SIGTERM, signal.SIGHUP, signal.SIGINT
    for stop in stops:
        signal.signal(stop, lambda *_: sys.exit("stopped"))
    try:
        threads, tables, iceberg, arrow, catalog = test_configs(config, folder, secrets, kafka)
        docker_memory, needed = int(docker("info", "-f", "{{.MemTotal}}").stdout.strip() or 0), int(told[1]) * MB
        if 0 < docker_memory < needed:  # nothing or 0 when Docker does not say: docker run then tells why
            less = max(1, (docker_memory - 2 * GB) // (1000 * MB))  # 2 GB for the machine itself
            sys.exit(f"Docker has only {docker_memory / GB:.1f} GB on this machine and the test needs {needed / GB:.1f} GB. Use a larger one. Or try what "
                     f"this one has, when nothing else runs on it; the sync is killed when that is too little: --docker-options="
                     + shlex.quote(options_for(less, args.docker_options, limit, arrow)))
        run = ["-e", "IS_AI_AGENT=true", "-e", f"AI_AGENT_NAME={os.environ.get('AI_AGENT_NAME') or 'ai-skills'}", "-e", "TELEMETRY_DISABLED",
               "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "OLAKE_INDEX_DB_DIR=/mnt/config/index", "-v", f"{folder}:/mnt/config"]
        image = f"olakego/source-{args.source}:{args.release}"
        configs = ["--destination", "/mnt/config/destination.json", *catalog]
        container = name  # before it runs, so that a signal at this moment leaves nothing behind either
        started = docker("run", "-d", "--log-driver", "json-file", *run, f"--memory-swap={told[1]}m", *options, "--name", name, image,
                         "sync", "--config", "/mnt/config/source.json", *configs)
        if started.returncode:
            docker("rm", "-f", name)
            container = ""
            sys.exit(f"docker run failed: {started.stderr.strip()[-500:]}")
        peak, begin, minutes, told_at, watcher = [0.0], time.time(), 0, 0, None
        while (state := state_of(container))["running"] and not state["killed"]:
            if not (watcher and watcher.is_alive()):  # docker stats can end before the sync
                watcher = threading.Thread(target=watch_memory, args=(container, peak), daemon=True)
                watcher.start()
            time.sleep(1)
            minutes = (time.time() - begin) / 60
            if minutes < told_at + 0.25:
                continue
            told_at = minutes
            log = log_of(container)
            if "OutOfMemoryError" in log:  # OLake can hang after it
                break
            measured, chunks, total = progress(log, threads, tables)
            left = f"at most about {max(1, minutes * (total - chunks) / chunks):.0f} min left" if chunks else "no chunk read yet"
            so_far = (f"{messages_read(folder):,} messages read" if kafka else
                      f"{chunks} of {total} chunks read, {measured} of {len(tables)} tables measured, {left}")
            print(f"{minutes:.0f} min: {so_far}, peak {peak[0] / GB:.1f} GB", flush=True)
            if measured >= len(tables) and chunks < total and not args.whole:
                stopped = "measured"
            elif minutes > args.max_minutes:
                stopped = "time"
            if stopped:
                docker("stop", "-t", "30", container)
                break
        amount = messages_read(folder) if kafka else progress(log_of(container), threads, tables)[1]
        state = state_of(container)
    finally:
        for stop in stops:
            signal.signal(stop, signal.SIG_IGN)
        try:
            if container:
                log = clean_up(container, run, options, [image, "clear-destination", *configs], iceberg, config / "memory_test.log")
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            if folder.exists():
                print(f"could not delete {folder}, a leftover of the test: delete it yourself")
    if state["killed"] or "OutOfMemoryError" in log or not stopped and state["code"] == 137:
        sys.exit(f"KILLED at {limit:g} GB: too low. Keep the estimate if it is higher, or the last limit that passed. Else raise all the numbers by half and measure again.")
    if not stopped and state["code"]:
        sys.exit(f"the sync failed, see {config / 'memory_test.log'}: {log.strip().splitlines()[-1][-300:] if log.strip() else 'it is empty'}")
    if stopped == "time":
        end = "the last message" if kafka else "the end of the tables" if args.whole else "every table had all threads on it"
        sys.exit(f"stopped after {args.max_minutes:g} min, before {end}: the peak of {peak[0] / GB:.1f} GB can still grow. "
                 "Keep the limit from before this test, or measure again with a larger --max-minutes.")
    if not amount or not peak[0]:
        what = "docker stats showed no memory" if amount else "nothing was read"
        sys.exit(f"{what}, so nothing was measured: see {config / 'memory_test.log'}. Keep the limit from before this test.")
    read = f", {amount:,} messages read" if kafka else f", stopped after {chunks} of {total} chunks, the first rows of the tables" if stopped else ""
    print(f"measured peak: {peak[0] / GB:.1f} GB in {minutes:.0f} min{read}")
    enough = in_steps(1.2 * peak[0] + 0.5 * GB)  # peaks of the same sync differed by up to 19%
    print(f"limit from the test: {enough:g} GB (docker run {options_for(enough, args.docker_options, limit, arrow)})")


if __name__ == "__main__":
    main()
