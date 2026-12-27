# The checks on OLake PRs

Never rerun a suite locally to replace a CI result.

```bash
gh pr checks <n> --repo datazip-inc/<repo> --json name,state,bucket,workflow,link   # bucket: pass, fail, pending, skipping, cancel
gh pr checks <n> --repo datazip-inc/<repo> --required                                 # only the checks that block the merge
gh run view <run id> --repo datazip-inc/<repo> --json jobs                           # jobs and steps
gh run list --repo datazip-inc/<repo> --branch <head branch> --status waiting --json databaseId,name
gh api repos/datazip-inc/<repo>/actions/runs/<run id>/pending_deployments --jq '.[] | "\(.environment.name) can_approve=\(.current_user_can_approve)"'
```

## What waits for an approval

| Repo | Environment | Jobs |
| --- | --- | --- |
| olake-go | `integration_tests` | the integration test per driver (11 to 29 min each), backward compatibility with staging, the memory benchmarks; the harness against older releases runs only on a PR into `master` or a manual run |
| olake-go | `ai-code-review` | `Claude Code Review` and `AI Code Review`, both until the trial that compares them ends; only some maintainers can approve them |
| olake-go | `Performance Testing` | performance tests, only on `staging` to `master` |
| olake-ui | `integration_tests` | Docker-in-Docker plus Playwright, about 7 min |
| olake-helm | `integration_tests` | `Approve Integration Tests`, then Docker-in-Docker, only when `worker/**` changes; it clones olake-ui's default branch, so it can fail for reasons outside the PR |

A job waiting for approval is pending, not failed.
"Re-run failed jobs" asks for the approval again.
Unit tests, lint, build, security scans, the title and Jira checks and the CLA run without approval.
In olake, `Tests` runs only when the paths listed in `.github/workflows/tests.yml` change.

## The checks per repo

| Repo | Checks on a PR into the base |
| --- | --- |
| olake-go | `Go Build and Lint` (golangci, build-check), `Unit Tests` (Go and Java), `Go Security CI` (govulncheck, gosec, trivy-go, trivy-java), `Tests` (`Pre-Validation / Go checks + cache` compiles the test binaries, then the integration test per driver and compatibility with staging, behind `integration_tests`), `Documentation Check` (the template's Documentation box), `Jira Ticket Check`, `Claude Code Review` and `AI Code Review` (behind `ai-code-review`), the `All Required Checks Passed` roll-up, CLA |
| olake-ui | `golang-ci`, `frontend-build` (lint, format, build), `security-ci`, `integration-test` (Docker-in-Docker and Playwright, behind `integration_tests`), `jira-ticket` ("Jira Ticket Required" or "GitHub Issue Required"), `prevent-direct-master-prs`, CLA |
| olake-helm | `golang-ci`, `security-ci`, `helm-lint` (chart lint and unit tests when `helm/**` changes), `helm-docs` (`make docs` output committed), `integration-test` (when `worker/**` changes; its `Approve Integration Tests` job waits for `integration_tests`), CLA |
| olake-docs | `test-deploy` (`npm ci`, `og-images --check`, typecheck, build) |
| ai-skills | `validate` (skills, secrets, memory estimates), `code-refs` (paths, what `olake-memory-sizing` reads of olake-go), CLA |

## Known failures and what they are

From the logs of 457 failed runs across the four repos (December 2026).
Match the error text, not the check's name.

| Error text in the log | Where | Kind | What to do |
| --- | --- | --- | --- |
| `Error: Not equal`, `the Iceberg row with key ... is not expected`, `streams: discovered ... does not match` | olake-go tests | Real (50 of 54 never passed on a rerun) | Fix it |
| `X undefined (type ... has no field or method Y)` | Any Go job | Real; mostly a Dependabot bump that changed an API | Fix it, or hold the package back |
| `compare.go:<n>: column <col> differs in <n> row(s)` | olake-go backward compatibility | Real | A state-version gate is missing (`olake-test-change`) |
| `went over its memory limit of <n> MiB: ... OOM-killed` | olake-go tests | Real (12 of 14) | Fix it unless the change cannot touch that path |
| `[TABLE_OR_VIEW_NOT_FOUND]` | olake-go Spark checks | Real | Fix it |
| `rpc error: code = Unavailable ... error reading server preface: connection reset by peer` (`[sparkerror]`) | olake-go Spark checks | Flaky | Rerun |
| `Could not connect to archive.ubuntu.com:80`, then `failed to solve: ... apt-get update` | olake-go image builds, every driver at once | Infrastructure | Rerun |
| `auth.docker.io/token: 429 Too Many Requests`, `authentication required`, `connection reset by peer` while pulling | Any image pull | Infrastructure | Rerun |
| `container <name> is unhealthy`, `failed to bind host port`, `'Wait for source + destination readiness' has timed out` | olake-go container setup | Infrastructure | Rerun |
| `deadlock victim` (MSSQL), `COORDINATOR_NOT_AVAILABLE` (Kafka), `SQL0911N` (Db2), `session marked for kill` (Oracle), `MinIO is unreachable` | olake-go unit tests on shared containers | Flaky (contention) | Rerun |
| `performance below benchmark: <n> rps against an average of <n>` | olake-go performance tests | Noise, unless the miss is large and repeats | `olake-pr` section 8 |
| `failed to start DinD container: ... context deadline exceeded` | olake-ui integration test | Infrastructure | Rerun |
| `OLake UI startup failed`, `service "kind-setup" didn't complete successfully` | olake-helm integration test | Not the PR: it clones olake-ui's default branch, unpinned | Check olake-ui's default branch; report |
| `crit unable to find 'v<version>'` from `securego/gosec` | Go Security CI | Infrastructure (tool install) | Report; rerun later |
| `Vulnerability #1: GO-...`, `Found in ... Fixed in ...` that also fails on other open PRs | govulncheck | Not the PR: a new advisory | `olake-vuln-fix`, own PR |
| `linux_arm64/compile` or `asm: signal: segmentation fault` | olake-go release builds | Flaky (arm64 emulation) | Rerun |
| `curl: (28) Failed to connect to public.dhe.ibm.com` | olake-go Db2 build | Infrastructure | Rerun |
| `Documentation Required`, `Jira Ticket Required`, `GitHub Issue Required` | PR text checks | The PR's text | Edit the title or description; a rerun reuses the old text, so only a newer run counts |
| `Refusing to check out fork pull request code from a 'pull_request_target' workflow` | Claude Code Review | Not the PR (workflow) | Report |

Rules:

1. Ignore the final `Process completed with exit code`: background steps print late. Search the whole log with the grep of section 1 of the skill, and start from its first match that is an error.
2. A failure is infrastructure only when the log shows an infrastructure error of the table, however early the job died: a compile error or a broken image build before `go test` is real.
3. Every matrix job failing at the same setup step with such an error is an outage; one driver failing alone with one points at that driver's outside dependency.
4. A test assertion is real unless the same commit has passed; the same assertion again on a rerun is real.
5. A performance or memory miss is real only when it is large, repeats on a rerun, and the change touches that path.
