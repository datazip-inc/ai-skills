# Work order

The one file every step of a piece of work reads and extends.
It lives at `~/.olake-dev/work/<id>/work-order.md`, with `<id>` = `YYYYMMDD-HHMM-<short-name>` in lowercase letters, digits and dashes.
Everything the work produces (reproductions, scripts, results, logs, screenshots, PR bodies) goes in the same folder; nothing is written into a repo except the change itself.

## Rules

- Every test, battle-script case and PR claim cites a requirement number (`R1`, `R2`, ...).
  A check with no `R` number is a regression guard, tagged `guard`, or it is removed.
- An expected result comes from the request, an issue, a PRD, a message or the user's answer, never from the code being changed.
- A requirement found later is added as a new `R` and shown to the user; an approved one is never changed silently.
- A subagent working on one repo gets this file's path as its contract, and writes only its repo's rows under Progress and Results.
- Paths are relative to each repo's root; repos are named olake, olake-ui, olake-helm, olake-docs, ai-skills.

## Template

Copy from the line below to the end of the file.

---

```markdown
# <Title: what changes, in a few words>

Id: <id>
Type: feature | bug | patch
Status: draft | approved | developing | testing | shipping | done
Approved: <date, and what the user approved: requirements, test plan, PR plan>

## Request

<The user's prompt, word for word, or a short quote and a link.>
Sources: <issue, PRD, ticket, message, logs: path or link for each; "none" when the user said there is none>

## Requirements

| R | Behaviour | Where it shows | Source | Checked by |
| --- | --- | --- | --- | --- |
| R1 | <what must happen, observable by a user> | <CLI output, destination table, UI screen, API response, log line> | <request, issue #, user answer> | <unit, functional, integration, battle script, e2e, compatibility, benchmark> |

Out of scope: <what this work does not change, with the reason>

## Cause (bugs only)

- Component and version: <driver vX.Y.Z, UI vX.Y.Z, worker image>
- Where: <repo, file, function>, at <tag>
- Why: <the condition that fails, and how the user's input reaches it>
- Reproduction: <command or test, the level used> -> <exact failing line>
- On staging: <reproduces | already fixed in <commit>>

## Impact map

| Repo | Change type | Files and symbols | Why |
| --- | --- | --- | --- |
| olake | <row of change-types.md> | <path: symbol> | <reason> |

Not affected: <repo: reason, for each repo with no row above>
Docs: <olake-docs pages and pictures from docs-map.md, or "none: <reason>">
Agent-note: <needed: what it says | none>

## Test plan

| Level | Applies | Why | Cases (R numbers) |
| --- | --- | --- | --- |
| Unit | yes or no | <reason> | <R1, R2> |
| Functional (unit tests against live instances) | | | |
| Integration | | | |
| Battle script | | | |
| Backward compatibility | | | |
| Performance run (olake-pr) | | | |
| Full stack (olake-e2e-test) | | | |

## PR plan

| Order | Repo | Branch | Base | Title | Screenshots | Depends on |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | olake | <type>/<name> | staging | <type(scope): subject> | no | - |

Merge order: <and why>
Docs work: <starts after the user approves it>

## Progress

| Repo | Step | State | Evidence |
| --- | --- | --- | --- |
| olake | develop | todo, doing, done, blocked | <path in the work folder, or command and result> |

## Results

| R | Result | Evidence |
| --- | --- | --- |
| R1 | PASS, FAIL or NOT RUN | <test name and result line, query result, log line; for NOT RUN, why> |

## Test evidence

Written by `olake-test-change`; `olake-pr` commits only when it is here and its change id matches the tree.

Change id: <per repo: commit + hash, computed as olake-test-change section 4 says>
Battle: <runs path; asserted n/n passed; staging fails <cases> (fix only); faults caught n/n; green runs <RUN_ID>, <RUN_ID>>
Compatibility olake: <upgrade run from <release tag>: assertions n/n; harness: in CI after the push; or not applicable: reason>
Compatibility olake-ui and worker: <compat-checklist.md; live run assertions n/n, or not needed: reason>
Not run: <level and why, with the user's acceptance>

## Decisions

- <date>: <decision> - <reason>
```
