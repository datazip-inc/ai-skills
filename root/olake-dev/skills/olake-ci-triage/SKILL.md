---
name: olake-ci-triage
description: "For OLake's own developers: find why a pull request check is red in olake, olake-ui, olake-helm, olake-docs or ai-skills, tell a real failure from a flaky or infrastructure one, and rerun or fix it. Use for 'why is CI red', 'this check failed', 'is this test flaky'."
metadata:
  status: experimental
  verified: "2026-12-24, olake staging, olake-ui staging, olake-helm staging, olake-docs master"
---

# Triage a red check on an OLake PR

Finds the failing job and the line that failed, decides whose problem it is, and does the one thing that follows from it.
Only for someone changing OLake's code: a user goes to `olake-protocol`, and when it is unclear which, follow `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).

## Rules

1. Read the failure before deciding: the job's log, never only the check's name or colour.
2. Never run the big suites locally to check a CI result: the integration suites, the compatibility harness, `TestDinDIntegration`, Playwright or the performance tests. Reproducing one failing unit test or lint error locally is fine.
3. A rerun, an approval or a comment changes GitHub: ask first, as rule 1 of `olake-pr` says, and approve an environment only as its rule 6 allows.
4. Rerun a job at most once for one failure. A second failure is real until shown otherwise.

## 1. Find the failure

```bash
gh pr checks <n> --repo datazip-inc/<repo> --json name,state,bucket,workflow,link --jq '.[] | select(.bucket=="fail" or .bucket=="pending")'
gh run view <run id> --repo datazip-inc/<repo> --json jobs \
  --jq '.jobs[] | select(.conclusion=="failure") | "\(.databaseId) \(.name): \([.steps[] | select(.conclusion=="failure") | .name] | join(", "))"'
gh run view --job <job id> --repo datazip-inc/<repo> --log | grep -a -n -i -E \
  '##\[error\]|error:|error response|\bfail[:[:space:]]|panic:|undefined|timed out|deadline exceeded|failed to|could not connect|unhealthy|too many requests|connection reset|oom-killed|authentication required|startup failed|complete successfully|unable to find|segmentation fault' | head -40
```

`--log-failed` names every step "UNKNOWN STEP" and its last lines are the job's cleanup: take the step from the first command and the error from the grep (`-a`, since scanners print box-drawing characters).
Write down, per failing job: the job, the failing step, the first error line, and the PR's head commit it ran on.
One cause often fails several jobs at once (a compile error fails lint, unit tests, gosec and the tests' build): group them and report the cause once.
A roll-up check such as olake-go's "All Required Checks Passed" only repeats the others: skip it.

A pending check is not a failure: a job waiting for an environment approval (`integration_tests`, `ai-code-review`, `Performance Testing`) is listed as waiting.

## 2. Decide whose problem it is

| Kind | Signs | What to do |
| --- | --- | --- |
| The PR | A compile error, a failed unit test or assertion in code the PR touches, a lint finding on a changed line, `go mod tidy -diff` output, a missing template section, a title without a conventional type or an `OL-<n>` key | Fix it with `olake-develop`, then commit through `olake-pr`; for a title, edit the title |
| A dependency bump breaks unchanged code | A Dependabot or upgrade PR, and compile errors in code it did not touch (an API the new version removed) | `olake-vuln-fix` section 3: ask the user whether to port the code to the new API or hold that package back; ask before pushing to a Dependabot branch, or open a replacement PR |
| Already fixed on the base | The failure is fixed by a commit on the base the PR does not have yet: `gh api repos/datazip-inc/<repo>/compare/<head sha>...<base>` lists the commits it is missing | Ask to merge the base into the branch; nothing to fix in the PR |
| Already broken on the base | The same job fails on the base without this PR (the commands below the table) | Report it with that run's link; do not fix it in this PR |
| A new advisory | `govulncheck` or `trivy` flags a package the PR did not change, and the base has no fix for it yet (the row above) | Hand it to `olake-vuln-fix`, as its own PR |
| Infrastructure or flaky | The error text matches a flaky or infrastructure row of `references/checks.md`, "Known failures" (and its rules): a runner lost, a timeout, a registry or network error, a service that did not start, a known flaky job | Rerun the failed jobs once (`gh run rerun <run id> --failed --repo datazip-inc/<repo>`), after asking; a second failure goes back to this table as real |

Pushes to the base run almost no checks, so look for the same job where the base's code is really tested:

```bash
# olake-go: the merge queue runs of the base
gh run list --repo datazip-inc/olake-go --event merge_group --workflow <file> --limit 20 --json headBranch,conclusion,createdAt,url \
  --jq '.[] | select(.headBranch | startswith("gh-readonly-queue/<base>/"))'
# olake-ui, olake-helm: the checks of the newest PRs merged into the base
gh pr list --repo datazip-inc/<repo> --state merged --base <base> --limit 5 --json number,mergedAt,url
gh pr checks <number> --repo datazip-inc/<repo>
```

A cancelled or missing job says nothing: look at the next older run. When none ran the job, say the base is unknown; that does not make the failure the PR's.

When the signs fit none of these, reproduce the smallest piece locally (one unit test with `-run`, the linter on one package) and decide from that.

## 3. Report

One line per failing job: the job, the kind, the evidence (the error line and the log link), and what was done or is proposed.
For a failure the PR caused, name the file and line; for one it did not cause, the base run or the advisory that shows it.

## Next

- Fix a failure the PR caused: `olake-develop`, then `olake-pr` section 5 for the commit.
- A new advisory: `olake-vuln-fix`.
