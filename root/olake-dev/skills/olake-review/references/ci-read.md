# Reading CI for a PR

Never rerun a suite locally to replace a CI result.

```bash
gh pr checks <n> --repo datazip-inc/<repo> --json name,state,bucket,workflow,link   # bucket: pass, fail, pending, skipping, cancel
gh pr checks <n> --repo datazip-inc/<repo> --required                                 # only the checks that block the merge
gh run view <run id> --repo datazip-inc/<repo> --log-failed                           # the failing steps of a run
gh run list --repo datazip-inc/<repo> --branch <head branch> --status waiting --json databaseId,name
gh api repos/datazip-inc/<repo>/actions/runs/<run id>/pending_deployments --jq '.[] | "\(.environment.name) can_approve=\(.current_user_can_approve)"'
```

## What waits for an approval

| Repo | Environment | Jobs |
| --- | --- | --- |
| olake | `integration_tests` | the integration test per driver (11 to 29 min each), backward compatibility with staging, the memory benchmarks; the harness against older releases runs only on a PR into `master` or a manual run |
| olake | `ai-code-review` | the two AI reviews; only some maintainers can approve it |
| olake | `Performance Testing` | performance tests, only on `staging` to `master` |
| olake-ui | `integration_tests` | Docker-in-Docker plus Playwright, about 7 min |
| olake-helm | `integration_tests` | Docker-in-Docker, only when `worker/**` changes; it clones olake-ui's default branch, so it can fail for reasons outside the PR |

A job waiting for approval is pending, not failed.
"Re-run failed jobs" asks for the approval again.
Unit tests, lint, build, security scans, the title and Jira checks and the CLA run without approval.
In olake, `Tests` runs only when the paths listed in `.github/workflows/tests.yml` change.
