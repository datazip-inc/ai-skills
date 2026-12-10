# Changelog

All notable changes to the OLake agent skills. Versions match `version` in
`olake-go/.claude-plugin/plugin.json`.

## Unreleased (0.1.0)

### Added

- Skills: `olake-protocol` (entry: check, discover, sync, verify), `olake-troubleshoot`,
  `olake-driver-abstract`, `olake-driver-postgres`, `olake-destination-abstract`,
  `olake-destination-iceberg` (local REST catalog + MinIO stack).
- Scripts: `run_sync.sh` (runs a stage, prints a summary), `triage_logs.py` (matches a log to known
  errors), `olake_init.sh` (writes an OLake block to the user's project `AGENTS.md` / `CLAUDE.md`).
- Commands: `/olake-poc`, `/olake-debug`, `/olake-init`.
- Hook: points the agent to `olake-protocol` on OLake prompts, on config questions in a folder with an
  OLake setup, and again after compaction.
- `AGENT_SETUP.md` and README "For AI agents": install, else use or make a clone at `~/.olake/ai-skills`,
  else read the skills from GitHub.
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

### Changed

- Layout: `olake-go/skills/<group>/<skill>/`; `olake-ui/` and `olake-helm/` are placeholders.
- Links to the olake repo point to `master`.

### Removed

- `olake-go/OLAKE_VERSION`, `bump_olake.py` and the `olake-bump` workflow: the skills keep no OLake version
  and run the latest release.
- The once-a-day check for newer skills in the hook and `run_sync.sh`.
- `olake-protocol` description starts with "Use for any OLake task".
