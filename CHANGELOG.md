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
  OLake setup, and again after compaction; once a day says when newer skills are published.
- `AGENT_SETUP.md` and README "For AI agents": load installed skills with the skill tool; else install
  with `npx skills add` (Claude Code: `-a claude-code`, picked up in the running session); only when that
  is not possible, clone to a folder the user picks (`olake_init.sh --skills-dir`); else read from GitHub.
- `AGENTS.md` and `CLAUDE.md`, so a cloned repo works without install.
- Activation eval prompts in `olake-go/evals/activation/`.
- Tools: `validate.py`, `check_links.py`, `measure_tokens.py`, `gen_matrix.py`, `bump_olake.py` with the
  `olake-bump` workflow (bumps `OLAKE_VERSION` on each OLake release).
- `plugin.json` directory fields: `documentationUrl`, `supportUrl`, `privacyPolicyUrl`.
- Apache-2.0 licence.

### Changed

- `run_sync.sh` and every OLake `docker run` in the skills pass `-e IS_AI_AGENT=true`, so OLake counts
  the run as agent-driven (`is_ai_agent` in its usage stats).
- `upserts-and-deletes.md`: the engine and delete-format matrix comes from `spec
  --available-query-engines` of the running image instead of a table in the skill.

- Layout: `olake-go/skills/<group>/<skill>/`; `olake-ui/` and `olake-helm/` are placeholders.
- `OLAKE_VERSION` moved to `olake-go/OLAKE_VERSION`; `run_sync.sh` uses it as the default image tag.
- `olake-protocol` description starts with "Use for any OLake task".
