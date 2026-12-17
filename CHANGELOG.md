# Changelog

All notable changes to the OLake agent skills. Versions match `version` in
`olake-go/.claude-plugin/plugin.json`.

## 0.2.0

### Added

- Codex plugins: `.codex-plugin/plugin.json` and `assets/icon.png` in `olake-go`, `olake-ui`, `olake-helm`
  and `root/olake-dev`, so each plugin can be submitted to the Codex plugin directory.
- `.agents/plugins/marketplace.json`, so Codex can add this repo with
  `codex plugin marketplace add datazip-inc/ai-skills`.
- `tools/validate.py` checks the Codex manifests and marketplace. Each plugin needs a
  `.codex-plugin/plugin.json` whose name and version match its Claude manifest. It must have the interface
  fields the directory needs, existing `./` asset paths and at most 3 default prompts. A skill description
  must not contain `<` or `>`.

### Fixed

- `olake-protocol`: the description no longer has `<database>`. Codex's skill validator rejects angle brackets.
- `olake-dev`: `.claude-plugin/plugin.json` sets `author` (`claude plugin validate` warned).

### Changed

- `olake-go`: driver and destination skills moved from `skills/drivers/<skill>/` and
  `skills/destination/<skill>/` to `skills/<skill>/` (Codex rejects nested skills). Skill names are
  unchanged. The empty `skills/features/` and `skills/experimental/` folders are gone; mark an unreleased
  skill with `status: experimental` instead.

### Removed

- `skills.sh.json`: `npx skills add` finds every skill in a plugin's `skills/` folder now that none is
  nested.

## Unreleased (0.1.0)

### Added

- Skills: `olake-protocol` (entry: check, discover, sync, verify), `olake-troubleshoot`,
  `olake-driver-abstract`, `olake-driver-postgres`, `olake-destination-abstract`,
  `olake-destination-iceberg` (local REST catalog + MinIO stack).
- `olake-destination-iceberg`: every catalog (Glue, Hive, JDBC, Nessie, Polaris, Lakekeeper, Unity, S3
  Tables, BigLake, Horizon) and storage (S3, GCS, Azure); `olake-destination-parquet`.
- Source skills: `olake-driver-mysql`, `olake-driver-mongodb`, `olake-driver-mssql`, `olake-driver-oracle`,
  `olake-driver-db2`, `olake-driver-s3`, `olake-driver-kafka`, with generated `config.md` and
  `type-mapping.md`.
- Scripts: `run_sync.sh` (runs a stage, prints a summary), `triage_logs.py` (matches a log to known
  errors), `olake_init.sh` (writes an OLake block to the user's project `AGENTS.md` / `CLAUDE.md`).
- Commands: `/olake-poc`, `/olake-debug`, `/olake-init`.
- Hook: points the agent to `olake-protocol` on OLake prompts, on config questions in a folder with an
  OLake setup, and again after compaction.
- `AGENT_SETUP.md` and README "For AI agents": load the skill for the task with the skill tool; else ask
  the user once and install with `npx skills add` (Claude Code: `-a claude-code`, picked up in the running
  session); without `npx`, clone to a folder the user picks (`olake_init.sh --skills-dir`); else read from
  GitHub. After a no, the agent does not ask again in that session.
- `skills.sh.json`: `npx skills add` installs every skill, the driver and destination skills included;
  `validate.py` fails on a plugin.json skill it would miss or a draft it would install.
- `olake_init.sh` does nothing in a checkout of OLake's own repos.
- `AGENTS.md` and `CLAUDE.md`, so a cloned repo works without install.
- Activation eval prompts in `olake-go/evals/activation/`.
- Tools: `validate.py`, `check_links.py`, `measure_tokens.py`, `gen_matrix.py`, `gen_config_refs.py`.
- `olake_tag.sh`: prints the latest OLake release; `run_sync.sh` uses it as the default image tag.
- Generated references name no OLake release and link to `master`; `spec` of the running image is right
  where they differ. CI no longer runs `gen_config_refs.py --check`.
- No skill or reference names the OLake, olake-ui, worker or chart release it was read from; the
  `olake_version` metadata is gone.
- A release in a skill only says from which release a feature applies ("from v1.3.0",
  "v1.3.0 or later"); `validate.py` fails on any other mention.
- `plugin.json` directory fields: `documentationUrl`, `supportUrl`, `privacyPolicyUrl`.
- Apache-2.0 licence.
- `olake-go`, `olake-ui` and `olake-helm`: a README, an icon, a display name and the directory fields in
  `plugin.json`, for a listing in Claude's plugin directory.

### Changed

- `run_sync.sh` and every OLake `docker run` in the skills pass `-e IS_AI_AGENT=true`, so OLake counts
  the run as agent-driven (`is_ai_agent` in its usage stats). `validate.py` fails on one that does not.
- `upserts-and-deletes.md`: the engine and delete-format matrix comes from `spec
  --available-query-engines` of the running image instead of a table in the skill.

- A missing skill: the agent tells the user which plugin to install, and no longer runs `npx skills add`,
  pulls a clone or reads skills from GitHub, in the skills and in the block `olake_init.sh` writes. It still
  installs missing tools after one question.
- Hook: a prompt about Iceberg or Parquet that does not mention OLake no longer triggers it.
- `check_update.py` skips a plugin from another marketplace, such as Claude's plugin directory.
- `install.md` no longer has the agent edit `~/.claude/settings.json` to turn on auto-update.
- `/olake-poc` asks before it writes the OLake block to the project's `AGENTS.md`.
- `install.md` links to Docker's and DuckDB's own Linux install steps, and installs Helm with snap, instead of
  piping a download into a shell.
- Layout: `olake-go/skills/<group>/<skill>/`; `olake-ui/` and `olake-helm/` are placeholders.
- Links to the olake repo point to `master`.

### Removed

- `olake-go` deploy skills (`olake-deploy-docker-compose`, `olake-deploy-helm`): use `olake-ui-deploy`
  and `olake-helm-deploy`.
- `olake-go/OLAKE_VERSION`, `bump_olake.py` and the `olake-bump` workflow: the skills keep no OLake version
  and run the latest release.
- The once-a-day check for newer skills in the hook and `run_sync.sh`.
- `olake-protocol` description starts with "Use for any OLake task".
