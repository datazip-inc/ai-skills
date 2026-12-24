---
name: olake-test-change
description: "For OLake's own developers: battle-test a code change before its PR with a repeatable edge-case script, and check backward compatibility for existing jobs and installs. Use for 'battle test this', 'is this backward compatible', 'will this break existing jobs on upgrade'."
metadata:
  status: experimental
  verified: "2026-12-22, olake staging, olake-ui staging, olake-helm staging"
---

# Battle-test an OLake change

Proves a change works the way the work order says, finds the ways it fails, and checks that existing jobs and installs keep working after the upgrade.
Runs after `olake-develop` has made the change and its in-repo tests pass, and before `olake-pr` commits it.
Only for someone changing OLake's code: a user goes to `olake-protocol`, and when it is unclear which, follow `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

Two kinds of tests, kept apart:

- In-repo tests (unit, functional, integration) go in the PR: few cases that show the expected behaviour. `olake-develop` owns them.
- The battle script stays in the work folder, never in a repo: it attacks the change from every side, and reruns after every fix until nothing new breaks.

## Rules

1. Expected values come from the work order's requirements, the seed data or a build without the change, never from the changed code.
   A case the requirements do not cover is a new requirement: add it to the work order and show it to the user.
   A requirement that changes after the cases are written goes through `olake-develop` step 5.4 first; then the cases follow it.
2. The battle script drives only what a user drives: the built image or binary, the UI API, the source and the destination. It imports nothing from the change.
3. Testing needs no approval. Never switch branches, stash or edit tracked files in the user's checkouts: builds come from git worktrees or `git archive`.
4. Set `IS_AI_AGENT=true` and `AI_AGENT_NAME=<your agent name>` on every OLake run and container, and leave telemetry on: test runs count too, and these two tell them apart. Only the user turns telemetry off (`TELEMETRY_DISABLED=true`).
5. A check that fails is reported with its case, expected value, actual value and log path; never weaken a check to make it pass.

## Which levels apply

Read the work order's test plan; it says which rows apply and why.

| Level | Applies when | How |
| --- | --- | --- |
| Battle script | Every feature or fix with behaviour a user can see; not for a frontend-only change, which the screenshots and in-repo tests cover | [references/battle-script.md](references/battle-script.md) |
| Backward compatibility, olake | The change touches what an existing job reads, types or writes, or its state or catalog | An upgrade run locally (previous release, then the change); the full harness in CI: [references/compatibility-olake.md](references/compatibility-olake.md) |
| Backward compatibility, olake-ui and worker | Always the checklist; a live upgrade run when the checklist says so | [references/compatibility-ui.md](references/compatibility-ui.md) |

A row the test plan says does not apply is skipped; a row it forgot is added to the work order and shown to the user.

Review mode, for `olake-review`: the review's requirements stand in for the work order, the build is the PR's head (`refs/review/pr-<n>`) and the base build is the PR's base branch.
Run every battle script with `BRANCH_REF=refs/review/pr-<n> STAGING_REF=origin/<base>`: without them it builds the reviewer's own checkout, not the PR.
A failing case counts when it fails twice; for a fix, its cases must fail on the base build.
There is no fault loop, no two-green rule and no Test evidence block; the results go in the review's `review.md`.

## 1. Case table

When the battle script applies, its case table is part of the work order and was approved with it (`olake-develop` step 5).
Without one, write it now in `~/.olake-dev/work/<id>/battle/cases.md`, as `battle-script.md` says, and show it to the user before running anything.

## 2. Build the script

1. In `~/.olake-dev/work/<id>/battle/`, write `battle.sh`. It sources [scripts/battle-lib.sh](scripts/battle-lib.sh) and holds only the cases.
2. It builds the branch from its files as they are now, uncommitted edits included (`BRANCH_REF=WORKTREE`, the default), and `origin/staging` and, for an upgrade case, the latest release, all from `git archive`; each build is cached by its change id or commit.
3. Run it on the branch. A case that cannot run (missing stack, wrong setup) is fixed in the script before any result counts.

## 3. Run until battle-tested

After every change to the code, rerun the whole script, never only the case that failed.

1. Run `battle.sh` with a fresh `RUN_ID`. Each failure is a bug in the change or in the script: decide which from the requirement, fix it, and rerun.
2. For a fix: run it with the build of `origin/staging`. The cases of the fixed requirement must fail there; a case that passes on staging does not prove the fix.
3. Fault loop, once the script first goes green: one fault per requirement with an asserted case, as `battle-script.md` says. A fault the script does not catch means the script is wrong: fix the script, not the fault.
4. Run the compatibility levels that apply: the upgrade runs locally. The integration suite and the full compatibility harness run in CI, not here.

The change is battle-tested when all of these hold:

1. Every case ran, and every asserted check passes on the branch.
2. For a fix, the fixed requirement's cases fail on staging.
3. Every fault is caught.
4. Two full green runs in a row, with fresh `RUN_ID`s and no code change between them.
5. Every edge variant of `battle-script.md` is a case, or `cases.md` says in one line why it does not apply.
6. Each upgrade run that applies passed, or found a difference that is now gated and passes.

## 4. Record the evidence

Add a `## Test evidence` block to the work order. `olake-pr` refuses to commit without it, or when its change id no longer matches the tree.

```
## Test evidence

Change id: <tree id>, per repo
Battle: ~/.olake-dev/work/<id>/battle/runs/; asserted <n>/<n> passed; staging fails <case ids> (fix only); faults caught <n>/<n>; green runs <RUN_ID>, <RUN_ID>
Compatibility olake: upgrade run from <release tag>: <assertions passed n/n>; harness: in CI after the push; or not applicable: <reason>
Compatibility olake-ui and worker: compat-checklist.md; live run: <assertions passed n/n>, or not needed: <reason>
Not run: <level and why>, with the user's acceptance
```

The change id is the git tree id of the repo's files as they are now, uncommitted edits and new files included, the same id the battle script builds by. Run it for each changed repo:

```bash
bash -c '. "$1" && REPO_DIR=$2 && change_id' _ "${CLAUDE_SKILL_DIR}/scripts/battle-lib.sh" <repo worktree>
```

Every requirement is PASS under Results, or NOT RUN with the user's explicit acceptance.
Then tell the user the result in a few lines, and hand over to `olake-pr`.

For the PR description's testing section: the case table cut to case, expected and result; that staging failed first, for a fix; the compatibility command, baseline and result; the state-version entry, when one was added; and what was not run.

## Next

- Commit the change and open its PR: `olake-pr`.
- A failure that needs a code change: back to `olake-develop` step 6, then rerun from section 3 here.
- Deploy the full stack the script or the upgrade run needs: `olake-e2e-test`.
