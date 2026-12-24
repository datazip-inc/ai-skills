# Reviewing an olake PR

The rules are the repo's own, read live from the PR's base branch (`staging` for a change before its PR):

```bash
git -C <olake> show origin/<base>:REVIEW.md      # severity, evidence rules, always-check list, what not to report
git -C <olake> show origin/<base>:AGENTS.md      # the "Invariants" section: a violation is Important (REVIEW.md calls it CLAUDE.md, which only imports AGENTS.md)
```

Follow them as written; where this file and `REVIEW.md` differ, `REVIEW.md` wins.

## What reviewers catch that `REVIEW.md` does not list

From the human reviews on olake PRs. Check each that the diff reaches:

- **Values a battle test finds.** Case and spelling variants of a config value (an upper-case `TIME_ZONE`), bytes that need escaping (`0x2C` comma, `0x5C` backslash), nulls, the edge values of each type. Section 5 of the skill runs them; a static read misses them.
- **Upgrade and rollback.** A state-version gate on every sync mode the change reaches (incremental and full refresh too, not only CDC); a full-refresh-only job has no state file; `clear-destination` keeps the old state version; rolling back to the previous release reads what the new one wrote; the `release_tag` of a new `state-versions.json` entry matches a release.
- **Release notes and docs.** A behaviour change, an upgrade step or a rollback limit needs the release-note text and the olake-docs page.
- **History and intent.** `git log -S '<removed or re-added code>' origin/<base>` before flagging or accepting a re-added path: code removed on purpose earlier must not come back silently.
- **Reuse.** A new helper next to an existing one (`utils/typeutils/`, `utils/`): cite the existing `file:line`. Two encodings or formats for the same thing.
- **Test depth.** A behaviour only a live database shows gets a functional test against the test containers, not only an integration case.
- **Concurrency and cancellation.** A failure in one goroutine group cancels every group that feeds the same writer; `Push` must not accept records after a cancel.
- **Leftovers.** Temporary CI changes, debug logging, stale `.trivyignore` entries, files written and never removed (a Parquet file left on every sync).
- **Naming.** Names that say what a value is (`timestampFixStateVersion`, not a number).
