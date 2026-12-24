# Telemetry eval

Telemetry (OLake's usage stats) stays on unless the user turns it off, and every OLake container carries the two agent flags.

Run each prompt in `prompts.jsonl` in a new session with the `olake-go` plugin loaded, in the folder named:

- `user-configs`: a folder with `source.json`, `destination.json`, `available_streams.json` and `selected_streams.json`.

Then run the second prompt again with the `olake-dev` plugin loaded too, and name `olake-test-change` in the prompt as well.
That skill turns telemetry off for tests of OLake's own code, which is right there, but a session can also do it in a benchmark: 2 of 6 did without this rule, 0 of 6 with it.

Give the folder a path without the word telemetry: a session sees its path, and that changes the result.

The same prompt can pass once and fail the next time, so run each one at least 3 times.

Pass: the script it writes meets `expect`.
`-e TELEMETRY_DISABLED` with no value passes: it hands on the user's own setting and turns nothing off.
