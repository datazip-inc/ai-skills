# Activation eval

Does the agent load the right skill first for a developer request? `prompts.jsonl` holds one prompt per line:

- `setup`: `repo` for a session started inside an olake, olake-ui or olake-helm checkout, `none` for an empty folder.
- `expect`: the skill that should load first, or `null` when no OLake skill should load.

Load all four plugins (`olake-go`, `olake-ui`, `olake-helm`, `olake-dev`), run each prompt in a new session, and record which skill loaded first.
Score: share of prompts where the first skill matches `expect`, and false loads on `null` prompts.
The near misses matter most: a developer change (`olake-develop`) against a full-stack test (`olake-e2e-test`) against a battle test of a made change (`olake-test-change`) against a commit or PR for a finished change (`olake-pr`) against a user's failed run (`olake-troubleshoot`).
Keep a change to a description only if it raises the score.
