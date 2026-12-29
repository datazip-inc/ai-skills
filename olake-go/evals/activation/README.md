# Activation eval

Does the agent load the right OLake skill on its own? `prompts.jsonl` holds one prompt per line:

- `setup`: `none` for a fresh folder, `configured` for a folder where `olake_init.sh` has run and
  `source.json` / `destination.json` exist (prompts that do not say "OLake").
- `expect`: the skill that should load first (`olake-protocol`, `olake-troubleshoot`, `olake-memory-sizing`), or `null` when no OLake skill should load.

Run each prompt in a new session, once per variant, and record which skill loaded first:

| Variant | How |
| --- | --- |
| skills only | skills installed with `npx skills add`, no hook, no project block |
| plugin | Claude Code plugin (router hook on) |
| plugin + init | plugin, and `/olake-go:olake-init` run in the folder |

Score per variant: share of prompts where the loaded skill matches `expect`, and false loads on `null`
prompts. Keep a change (description, hook, project block) only if it raises the score.
