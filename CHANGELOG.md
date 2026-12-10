# Changelog

All notable changes to the OLake agent skills. Versions match `version` in each plugin's
`.claude-plugin/plugin.json`; all plugins share one version.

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
- `AGENT_SETUP.md` and README "For AI agents": install, else use or make a clone in a folder the user
  picks (`olake_init.sh` records it in the project block), else read the skills from GitHub.
- `AGENTS.md` and `CLAUDE.md`, so a cloned repo works without install.
- Activation eval prompts in `olake-go/evals/activation/`.
- Tools: `validate.py`, `check_links.py`, `measure_tokens.py`, `gen_matrix.py`, `bump_olake.py` with the
  `olake-bump` workflow (bumps `OLAKE_VERSION` on each OLake release).
- `plugin.json` directory fields: `documentationUrl`, `supportUrl`, `privacyPolicyUrl`, `license`.
- `olake-go/README.md`: what the plugin adds, and what it runs, reads, writes and fetches.
- Plugins `olake-ui` (deploy and manage the UI), `olake-helm` (Helm deploy) and `olake-dev`
  (`olake-e2e-test`: build and test olake, olake-ui and olake-helm branches together).
- Apache-2.0 licence.

### Changed

- Layout: one plugin per OLake repo (`olake-go/`, `olake-ui/`, `olake-helm/`), each with
  `skills/<group>/<skill>/`; `root/olake-dev/` for cross-repo development.
- `OLAKE_VERSION` moved to `olake-go/OLAKE_VERSION`; `run_sync.sh` uses it as the default image tag.
- `olake-protocol` description starts with "Use for any OLake task".
- `olake-protocol`, `olake-troubleshoot` and the compatibility matrix point to `olake-ui-deploy`,
  `olake-ui-manage` and `olake-helm-deploy` for the OLake UI and Kubernetes.

