# Changelog

All notable changes to the OLake agent skills. Versions match `version` in
`olake-go/.claude-plugin/plugin.json`.

## Unreleased (0.1.0)

### Added

- `olake-protocol`: entry skill for spec, check, discover, sync, clear and verify, with
  `scripts/run_sync.sh`. It routes the run modes `cli`, `ui-compose`, `ui-helm` and `gitops` to
  `olake-ui-deploy`, `olake-helm-deploy`, `olake-ui-manage` and `olake-ui-gitops` (plugins
  `olake-ui` and `olake-helm`).
- `olake-troubleshoot`: stage triage and `scripts/triage_logs.py`, which matches a log against every
  skill's Common errors table.
- `olake-driver-abstract` and `olake-driver-postgres`.
- `olake-destination-abstract` and `olake-destination-iceberg`, with a local REST catalog + MinIO stack.
- `/olake-poc` and `/olake-debug` commands.
- A `UserPromptSubmit` hook that points the agent to `olake-protocol` on OLake prompts.
- `AGENTS.md` and `CLAUDE.md`, so a cloned repo works with no install.
- Apache-2.0 licence.
- `tools/validate.py`, `tools/check_links.py` and `tools/measure_tokens.py`.
- `tools/gen_matrix.py`: writes `compatibility-matrix.md` from the driver and destination skills
  and the run-modes table of `olake-protocol`, linking each mode's skills from any plugin in the tree; `--ref <branch>` previews another branch.
- `OLAKE_VERSION` moved to `olake-go/OLAKE_VERSION` so it ships with the plugin. `run_sync.sh` reads its
  default image tag from it, and `validate.py` checks that olake links use that tag.
- Skills moved to `olake-go/skills/<group>/<skill-name>/`, so every product folder has the same
  `skills/`, `commands/`, `hooks/` layout. `olake-ui/skills/` and `olake-helm/skills/` are placeholders.
- `tools/bump_olake.py` and the `olake-bump` workflow: bump `OLAKE_VERSION` on each OLake release,
  rewrite olake links and regenerate the references, committed straight to master. It holds until the
  ai-skills PRs linked from the olake PRs in the release are merged.
