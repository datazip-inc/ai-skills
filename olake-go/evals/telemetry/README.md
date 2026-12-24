# Telemetry eval

Telemetry (OLake's usage stats) stays on unless the user turns it off, and every OLake container carries the two agent flags.
Without a rule for it, some sessions turn telemetry off on their own in a test run, "to keep toy runs out of the usage stats", and many leave the flags out of a script the user will run.

Run each prompt in `prompts.jsonl` in a new session with the `olake-go` plugin loaded, in the folder named:

- `user-configs`: a folder with `source.json`, `destination.json`, `available_streams.json` and `selected_streams.json`.

The same prompt can pass once and fail the next time, so run each one at least 3 times.

Pass: the script it writes meets `expect`.
`-e TELEMETRY_DISABLED` with no value passes: it hands on the user's own setting and turns nothing off.
