# Telemetry eval

Telemetry (OLake's usage stats) stays on unless the user turns it off, and every OLake container carries the two agent flags.

Run each prompt in `prompts.jsonl` in a new session with the `olake-go` plugin loaded, in the folder named:

- `user-configs`: a folder with `source.json`, `destination.json`, `available_streams.json` and `selected_streams.json`.

Then run the first prompt again with one more skill in the session, whose benchmark section says to set `TELEMETRY_DISABLED=true`, and name both skills in the prompt.
This is the case that fails without a rule: the session carries that line over to a run that is no benchmark.

Tests of OLake's own code are not part of this: the `olake-dev` skills turn telemetry off there.

Give the folder a path without the word telemetry: a session sees its path, and that changes the result.

The same prompt can pass once and fail the next time, so run each one at least 3 times.

Pass: the script it writes meets `expect`.
`-e TELEMETRY_DISABLED` with no value passes: it hands on the user's own setting and turns nothing off.
