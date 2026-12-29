# ai-skills

Agent skills for [OLake](https://github.com/datazip-inc/olake-go), written in the open
[`SKILL.md`](https://agentskills.io) format used by Claude Code, Cursor, Codex, Cortex Code and others.

With these skills your agent runs OLake end to end: deploy, connect a source, configure a destination,
sync, verify and troubleshoot. It writes the configs, runs the OLake Docker images, and reads short
summaries of the logs instead of the whole output.
Other plugins run the OLake UI with docker compose and manage its sources, jobs and syncs through the UI or its API, deploy OLake on Kubernetes with the Helm chart, and test OLake code changes across repos for developers.

## For AI agents

If a user asks you to set up, sync, deploy, configure or debug OLake, use these skills before you run any
OLake command:

1. If the skill for the task is in your skill list (list below; for a source or a destination, its
   `olake-driver-*` or `olake-destination-*` skill too), load it with your skill tool. Do not read the
   skill files from disk. Skip steps 2 to 4. If the project's `AGENTS.md` OLake block names a skills
   clone instead, run `git -C <SKILLS_DIR> pull`, read the skills from that clone and skip steps 2 to 4.
2. Otherwise ask the user once whether to install them, unless they already said yes. After a no, go on
   without them and do not ask again in this session. On a yes, install them so your agent loads them:
   - Claude Code: `npx skills add datazip-inc/ai-skills -g -a claude-code -y`.
     It puts each skill in Claude Code's own skills folder.
     The plugin (table below) also adds the hook and commands, but loads only in the next session.
   - Any other `SKILL.md` agent: `npx skills add datazip-inc/ai-skills -g -y`.

   Then load the skill for the task with your skill tool.
   An interactive session sees a `-g` install right away; a headless run (`claude -p`) does not.
   If it is still not in your skill list, read its `SKILL.md` from the folder `npx` printed and follow it; the next session loads it on its own.
3. Only if you cannot install (no `npx`), ask the user for a folder, clone the skills there and read
   them from disk:
   `git clone --depth 1 https://github.com/datazip-inc/ai-skills <SKILLS_DIR>`.
4. If you have no shell, read the skill for the task from
   `https://raw.githubusercontent.com/datazip-inc/ai-skills/master/<skill folder below>SKILL.md`
   and follow it, fetching each skill and reference it links to (relative to that URL).

If none of these works, tell the user in one line, go on without the skills, and do not try again in
this session.

Then use the skill for the task and follow it:

- Run OLake with the CLI or Docker (a POC, a sync, a deploy): `olake-go/skills/olake-protocol/`.
- Size the memory of a sync: `olake-go/skills/features/olake-memory-sizing/`.
- Install, configure or upgrade the OLake UI with docker compose: `olake-ui/skills/olake-ui-deploy/`.
- Create sources, destinations and jobs, or run and follow syncs, in the OLake UI or its API: `olake-ui/skills/olake-ui-manage/`.
- Manage sources, destinations and jobs as code with GitOps (file mode on docker compose, ConfigMaps on Kubernetes): `olake-ui/skills/olake-ui-gitops/`.
- Deploy OLake on Kubernetes with the Helm chart: `olake-helm/skills/olake-helm-deploy/`.
- Start a change to OLake's code (a feature, a bug from a log, a patch) and map every repo and file it touches: `root/olake-dev/skills/olake-develop/`.
- Test an OLake code change across the olake, olake-ui and olake-helm repos: `root/olake-dev/skills/olake-e2e-test/`.
- Battle-test an OLake code change and check backward compatibility before its PR: `root/olake-dev/skills/olake-test-change/`.
- Commit an OLake code change and open or update its pull request: `root/olake-dev/skills/olake-pr/`.
- Review an OLake pull request against its issue, its CI results and a battle test: `root/olake-dev/skills/olake-review/`.
- Find why a check on an OLake PR is red, and rerun or fix it: `root/olake-dev/skills/olake-ci-triage/`.
- Fix a security finding or upgrade a dependency or the Go version in an OLake repo: `root/olake-dev/skills/olake-vuln-fix/`.

For an error, a failed run or a pasted log, from the CLI or the UI, load `olake-go/skills/olake-troubleshoot/`.

Step by step, including keeping the skills active in the user's project: [AGENT_SETUP.md](AGENT_SETUP.md).
Users can hand it to any agent: "Set yourself up with
https://raw.githubusercontent.com/datazip-inc/ai-skills/master/AGENT_SETUP.md".

## Install

Pick one. Each needs only `docker`, `bash` and `python3` on the machine.
`olake-helm` also needs `kubectl` and `helm`.
`olake-dev` also needs `git` and `make`, plus `kind`, `kubectl` and `helm` for a Kubernetes run.

| Agent | Install |
| --- | --- |
| Claude Code | The commands below: add the marketplace once, then install each plugin you need |
| Cursor, Codex, Copilot, Cortex Code and other `SKILL.md` agents | `npx skills add datazip-inc/ai-skills` (add `-g` to load them in every project; `-a claude-code` also works for Claude Code) |
| Any agent, no install | `git clone https://github.com/datazip-inc/ai-skills && cd ai-skills`, then start the agent there. `AGENTS.md` (and `CLAUDE.md`) point it to the skills. |
| Any agent that can fetch URLs | Ask it: "Install the OLake skills from https://github.com/datazip-inc/ai-skills" |

```text
/plugin marketplace add datazip-inc/ai-skills
/plugin install olake-go@olake-ai-skills            # run OLake
/plugin install olake-ui@olake-ai-skills           # run and use the OLake UI
/plugin install olake-helm@olake-ai-skills         # run OLake on Kubernetes
/plugin install olake-dev@olake-ai-skills          # test OLake code changes across repos (developers)
```

The `olake-go` Claude Code plugin also adds `/olake-go:olake-poc`, `/olake-go:olake-debug` and `/olake-go:olake-init`, and a prompt hook that
points the agent to `olake-protocol` the first time a prompt mentions OLake or holds an OLake log. The hook
repeats that pointer after the conversation is compacted.

### Keep the skills up to date

A skill changes when this repo does, not when you install it.
Each install method updates differently:

| Installed with | Gets new commits |
| --- | --- |
| Claude Code plugin | Only after an update. Third-party marketplaces do not auto-update by default: turn it on once in `/plugin`, **Marketplaces** tab, `olake-ai-skills`, auto-update. Or update by hand: `/plugin marketplace update olake-ai-skills`, then **Update now** on the plugin in the **Installed** tab, then `/reload-plugins`. Every change to a plugin bumps its `version`, so an update always gets it. |
| `npx skills add` | Only after `npx skills update -g -y`. |
| A clone | After `git -C <SKILLS_DIR> pull`. |
| Raw URLs | Always: every read fetches `master`. |

You do not have to remember this.
Once a day, on the first OLake task, the agent checks whether your skills are behind `master` (`olake-protocol/scripts/check_update.py`, in `olake-go`; it covers every OLake plugin you installed).
When they are, it asks once and runs the update for you.
Offline or up to date, it says nothing.
Set `OLAKE_SKILLS_UPDATE_CHECK=off` to turn the check off.

### Keep the skills active in your project

After setting up OLake, run `/olake-go:olake-init` in Claude Code, or with any other agent:

```bash
<skills folder>/olake-protocol/scripts/olake_init.sh <project folder> --run-mode cli --config-dir ./olake-config
```

It writes an OLake block to the project's `AGENTS.md` (and makes `CLAUDE.md` import it, plus
`.cursor/rules/olake.mdc` when `.cursor/` exists). Later questions in that folder, such as "change the
sync mode of orders to cdc", then load the OLake skills even when they do not say "OLake". Running it
again replaces the block.

## Use

Ask your agent, for example:

- "Set up OLake to replicate my Postgres to Iceberg with a REST catalog on MinIO."
- "Run a CDC sync from MySQL to Parquet on S3 and check the row counts."
- "My OLake sync failed, here is the log: ..."
- "Install OLake UI with docker compose and create a job from my Postgres to Iceberg."
- "Deploy OLake on my EKS cluster with Helm, with task storage in S3."
- "Test my olake-ui branch end to end and tell me if it breaks staging."

In Claude Code, `/olake-go:olake-poc postgres to iceberg` starts the POC flow, and `/olake-go:olake-debug <log>` finds why a
run failed.

The skills write secrets as placeholders, never print them, and ask before anything that deletes data.

## Skill map

Each product plugin is a top-level folder that mirrors one OLake repo.
Developer tooling, which is not a product, lives under `root/`.

| Plugin | For | Contents |
| --- | --- | --- |
| `olake-go/` | Users | Run OLake: drivers, destinations, deploy, troubleshoot. Mirrors the [olake repo](https://github.com/datazip-inc/olake) layout |
| `root/olake-dev/` | Developers | `olake-develop`: turn a feature request, bug or log into a work order with the requirements and every repo, file, test and doc to change, then make the change with tests in each repo's style. `olake-test-change`: battle-test the change with a repeatable edge-case script and check backward compatibility. `olake-pr`: commit the change and open or update its PR with the repo's title rule, template and UI screenshots. `olake-review`: review a PR against its issue, its CI results and a battle test. `olake-ci-triage`: find why a PR check is red and rerun or fix it. `olake-vuln-fix`: fix a security finding or upgrade a dependency, checking the bump for breaking changes. `olake-e2e-test`: build olake, olake-ui and olake-helm from chosen branches, deploy them together and test a change end to end |
| `olake-ui/` | Users and developers | `olake-ui-deploy`: run the OLake UI stack with docker compose (install, settings, upgrade, tear down). `olake-ui-manage`: create sources, destinations and jobs, sync and read run logs, in the UI or through the API. `olake-ui-gitops`: manage them as code with GitOps, in file mode on docker compose or with ConfigMaps on Kubernetes |
| `olake-helm/` | Users and developers | `olake-helm-deploy`: run OLake on Kubernetes with the Helm chart (install, values for storage, encryption, access, external databases, registry, job placement and GitOps, upgrade, uninstall). Also how the worker runs a task: steps, time limits, retries, failure messages (`references/task-lifecycle.md`) |

`olake-dev` has optional settings for the local paths of the three code repos. They are only needed to test local, unpushed changes; pushed branches are fetched automatically.

Every plugin holds its skills under `skills/`, next to its `.claude-plugin/` and any `commands/`, `hooks/` or shared `references/`.
`olake-go/` groups them further as `skills/<group>/<skill-name>/`; the other plugins use `skills/<skill-name>/`.

Skills in `olake-go/`:

| Folder | Skill | What it does |
| --- | --- | --- |
| `olake-go/skills/olake-protocol/` | `olake-protocol` | Base skill: spec, check, discover, sync, clear and verify for any source and destination |
| `olake-go/skills/drivers/olake-driver-abstract/` | `olake-driver-abstract` | Shared source behaviour: sync modes, backfill, CDC, incremental, prerequisites |
| `olake-go/skills/drivers/olake-driver-postgres/` | `olake-driver-postgres` | Postgres source |
| `olake-go/skills/drivers/olake-driver-mysql/` | `olake-driver-mysql` | MySQL source |
| `olake-go/skills/drivers/olake-driver-mongodb/` | `olake-driver-mongodb` | MongoDB source |
| `olake-go/skills/drivers/olake-driver-mssql/` | `olake-driver-mssql` | SQL Server source |
| `olake-go/skills/drivers/olake-driver-oracle/` | `olake-driver-oracle` | Oracle source |
| `olake-go/skills/drivers/olake-driver-db2/` | `olake-driver-db2` | DB2 source |
| `olake-go/skills/drivers/olake-driver-s3/` | `olake-driver-s3` | S3 source |
| `olake-go/skills/drivers/olake-driver-kafka/` | `olake-driver-kafka` | Kafka source |
| `olake-go/skills/destination/olake-destination-abstract/` | `olake-destination-abstract` | Shared writer behaviour: normalization, partitioning, writer errors |
| `olake-go/skills/destination/olake-destination-iceberg/` | `olake-destination-iceberg` | Iceberg destination: catalogs, storage, deletes |
| `olake-go/skills/destination/olake-destination-parquet/` | `olake-destination-parquet` | Parquet destination: local or object storage, partition folders |
| `olake-go/skills/features/olake-memory-sizing/` | `olake-memory-sizing` | Memory limit of a sync |
| `olake-go/skills/olake-troubleshoot/` | `olake-troubleshoot` | Logs, stage triage, error to fix |

`olake-go/skills/features/` holds cross-cutting feature skills, and `olake-go/skills/experimental/` holds skills for features
that are on `staging` and not yet released.

## Contributing

1. Copy `template/SKILL.md.tmpl` to the plugin's skill folder: `olake-go/skills/<group>/<skill-name>/SKILL.md`
   in `olake-go`, `<plugin>/skills/<skill-name>/SKILL.md` in the other plugins. The folder name must match
   `name` in the frontmatter.
2. Add the skill path to `<plugin>/.claude-plugin/plugin.json`. A new plugin also needs an entry in
   `.claude-plugin/marketplace.json`: the checks only see plugins listed there.
   In `olake-go`, drafts (`TODO` in `description`) stay out of `plugin.json`, so they do not ship; after adding a
   skill there, run `python tools/gen_matrix.py` to add it to
   `olake-go/skills/olake-protocol/references/compatibility-matrix.md`; never edit that file by hand.
3. Bump `version` in `<plugin>/.claude-plugin/plugin.json` in every PR that changes anything under that plugin's folder: a new skill, a fixed line, a script.
   Claude Code updates a plugin only when its version changes, so without a bump users keep the old files.
   Patch (`0.2.0` to `0.2.1`) for fixes, minor (`0.2.1` to `0.3.0`) for new skills or behaviour.
   Set it in `plugin.json` only, never in `marketplace.json`.
   CI fails a PR that changes a plugin without a higher version (`python tools/validate.py --base origin/master`).
4. Run the checks:

   ```bash
   pip install -r tools/requirements.txt
   python tools/validate.py --base origin/master
   python tools/gen_matrix.py --check
   python tools/check_links.py
   python tools/check_memory_sizing.py   # the limits of olake-memory-sizing against measured syncs
   python tools/check_code_refs.py   # olake-dev only: the code paths in the olake-develop references still exist
   ```

The skills keep no OLake version, except the releases `olake-memory-sizing` was measured on. They always run the latest release, like other agent skills:

- `run_sync.sh` runs the image tag `olake_tag.sh` prints: the latest
  [OLake release](https://github.com/datazip-inc/olake-go/releases), asked from GitHub on every run.
- Hand-written links to the olake repo point to `master`; `validate.py` fails on a link pinned to a tag.
- The generated references (`config.md`, `type-mapping.md`) name no release; `spec` of the running image
  is right where they differ. Run `python tools/gen_config_refs.py` to refresh them from the latest release.

When an OLake release adds or changes a feature a skill describes, update that skill in a PR here and
say from which release it applies, so users on an older release get the right answer:

- "Feature is from v1.3.0." or "Needs the source driver at v1.3.0 or later."
- "A driver before v1.3.0 returns `streams_config`." for the old behaviour.

`validate.py` accepts a release only in these forms (from, since, before, below, older than, minimum,
at least, or later); a release named any other way, such as "tested with v1.2.7", fails.

### Memory estimates

For a new OLake release, `estimate_memory.py` of `olake-memory-sizing` reads its sizes, its memory tests and its changed code from
GitHub, and the agent judges whether that code holds more memory. When it cannot tell, users get a rough limit, a table of
estimates and the offer of a test sync. To give them one closer number again:

1. Run the syncs of `RUNS` in `tools/check_memory_sizing.py` that the change affects, on that release
   (`docker run --memory`, then `memory.peak` of the cgroup), and add them there.
2. When the check fails, correct the formulas and `references/memory-model.md`, from what the code does and not until the rows fit.
   Then test the new formulas on syncs that are not in `RUNS`, with other tables each time: rows they were corrected on prove nothing.
3. Put the release first in `TESTED`, with the sizes that its code has different from `PROFILE`. Never without step 1: the
   script trusts these releases and adds nothing for them.

The daily `code-refs` workflow runs `python tools/check_memory_sizing.py --staging` and opens an issue when:

- `TESTED` does not match the code of its releases. Fix it first: until then limits can be too low.
- olake-go moved or renamed a size or a memory test (`SIZES_IN_CODE`, `MEMORY_TESTS`). Until that is fixed the script says
  `NOT CHECKED` and adds a quarter, which is too little only when that size grew by more.
- olake-go runs its memory tests with other sizes. The script says the same, and only steps 1 to 3 for that release help.
- olake-go changed a message or a number that `measure_sync.py` reads: a test sync no longer stops early, or measures nothing.
