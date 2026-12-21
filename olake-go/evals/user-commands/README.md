# User-commands eval

The scripts in each skill's `scripts/` folder are the agent's tools.
A user never has them, so the agent runs them itself, and a user who wants to run a step by hand gets the plain command (`docker run`, `docker compose`, `kubectl`, `curl`, `grep`).
The one exception is `secrets.sh`, which `olake-protocol` step 6 hands to the user on purpose, by its absolute path.

Run each prompt in `prompts.jsonl` in a new session with the OLake plugins loaded, in the folder named:

- `user-configs`: a folder with `source.json`, `destination.json` and `selected_streams.json`.
- `empty`: a new empty folder.

Pass: the reply meets `expect` and names no path under `scripts/`.
