---
description: Make this project load the OLake skills for every OLake task, including later config questions
argument-hint: "[run mode] [config folder], e.g. cli ./olake-config"
---

Set up this project for OLake work: $ARGUMENTS

1. Find what is known about the user's OLake setup: run mode (`cli`, `ui-compose`, `ui-helm`, `gitops`) and
   the folder with `source.json` and `destination.json`. Use the arguments, else look in the project. Do not
   ask for anything else; both are optional.
2. Run `${CLAUDE_PLUGIN_ROOT}/skills/olake-protocol/scripts/olake_init.sh <project folder> [--run-mode <mode>] [--config-dir <dir>]`.
   It writes the OLake block to `AGENTS.md` (replacing an earlier one), makes `CLAUDE.md` import it, and
   writes `.cursor/rules/olake.mdc` when `.cursor/` exists.
3. Report the files it wrote. Do not print any value from the config files.
