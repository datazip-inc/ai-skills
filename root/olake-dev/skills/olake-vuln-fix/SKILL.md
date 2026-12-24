---
name: olake-vuln-fix
description: "For OLake's own developers: fix a security finding (trivy, govulncheck, Dependabot) or upgrade a dependency or Go in olake, olake-ui, olake-helm or olake-docs (Go, JS/TS, Java), checking breaking changes in code OLake uses. Use for 'fix this CVE', 'security CI fails', 'bump Go'."
metadata:
  status: experimental
  verified: "2026-12-24, olake staging, olake-ui staging, olake-helm staging, olake-docs master"
---

# Fix a vulnerability or upgrade a dependency

A small, repeatable job: find what is vulnerable, bump it everywhere it is pinned, check that the new version breaks nothing OLake uses, and raise the PR.
Only for someone changing OLake's code: a user goes to `olake-protocol`, and when it is unclear which, follow `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).
A bump that breaks something OLake uses is never fixed silently: tell the user and ask first (section 3).

## Rules

1. Keep it small: one PR per request, no other changes. Findings in the same repo and ecosystem can share a PR; its title names every ID.
   The version to pick is the highest release that clears the finding and changes nothing OLake relies on (section 3).
2. Run only the cheap checks of `references/pins.md`. Never run the integration suites, Docker-in-Docker, Playwright or olake's `make test.unit`: CI runs them.
3. No safe fix (no release fixes it, no bump reaches a shaded copy, or the user says no to the code change the fixed release needs): stop before changing anything, report each reason with its evidence and link, and let the user decide.
   Never add an ignore entry (`.trivyignore`, `.govulnignore`), dismiss an alert or add a workaround on your own; when the user chooses one, write the reason and the date on the line above it. Remove an ignore entry the bump makes stale.
4. Never switch branches or edit the user's checkouts: work in a git worktree from `origin/<base>`, as `olake-develop` section 6 says.
5. Set `IS_AI_AGENT=true` and `AI_AGENT_NAME=<your agent name>` on every OLake run and container, and leave telemetry on: test runs count too, and these two tell them apart. Only the user turns telemetry off (`TELEMETRY_DISABLED=true`).

## 0. Check for an existing fix

Before anything else, search the repo's open PRs and its PRs merged into the base for each ID (GO-, CVE-, GHSA-) and the package name; Dependabot's PRs count too.

```bash
gh pr list --repo datazip-inc/<repo> --state open --search "<ID or package>"
gh pr list --repo datazip-inc/<repo> --state merged --base <base> --search "<ID or package>"
```

A PR that moves the package to a fixed release, or names the finding as its fix, is an existing fix: stop, and give the user its link, state and author. A PR that only mentions the red check does not count.

## 1. Read the finding

From the failing `security-ci.yaml` run, a Dependabot alert, or the user's request:

```bash
gh run list --repo datazip-inc/<repo> --workflow security-ci.yaml --status failure --limit 5
gh run view <run id> --repo datazip-inc/<repo> --json jobs --jq '.jobs[] | "\(.databaseId) \(.name) \(.conclusion)"'
gh run view --job <job id> --repo datazip-inc/<repo> --log | grep -E -A6 'Vulnerability #|CVE-|GHSA-|Fixed in|Fixed Version'
gh api --paginate 'repos/datazip-inc/<repo>/dependabot/alerts?state=open&severity=high,critical' \
  --jq '.[] | "#\(.number) \(.security_advisory.ghsa_id) \(.dependency.package.name) \(.dependency.relationship) \(.dependency.manifest_path) vulnerable \(.security_vulnerability.vulnerable_version_range) fixed \(.security_vulnerability.first_patched_version.identifier // "none")"'
```

Write down, for each finding: the ID (GO-, CVE-, GHSA-), the package, the version in use, the fixed version, and where it comes from (a direct dependency, a transitive one and which parent pulls it, a copy shaded inside a jar, the Go standard library, or an OS package in an image).
A Go standard library finding (`net/http@go1.26.11`) means a Go version bump.

## 2. Choose the fix

| Finding | Fix |
| --- | --- |
| Go standard library | Bump the Go version everywhere it is pinned (`references/pins.md`) |
| Direct dependency | Bump it to the fixed version in every module, package file or pom that declares it |
| Transitive, and its parent's range already allows the fixed version | Refresh the lock only (`npm update <pkg>`, `pnpm update <pkg>`, `go get <module>@<version>`) |
| Transitive dependency | Bump the parent that pulls it when a fixed parent exists; otherwise an override (pnpm, npm) or a pin (Go `go.mod`). In Maven never pin the package itself, the policy in the writer's `pom.xml` forbids it: with no fixed parent, stop (rule 3); an exception is the user's choice, with its reason in the pom. With several parents, handle each: bump those that have a fixed release, and let the override cover the rest |
| The fix is a major version outside every parent's range | An override that forces the major; section 3 then checks it against each parent (module format, removed APIs) |
| Copy shaded inside a jar | Bump the jar that shades it; when no version of it ships the fix, stop (rule 3) |
| OS package in an image | Upgrade the package or the base image in the `Dockerfile` |
| No fixed version anywhere | Stop (rule 3) |

Find the parent of a transitive package with `go mod why -m <module>`, `pnpm why <pkg>`, `npm explain <pkg>` or `mvn dependency:tree -Dincludes=<group>:<artifact>`.
Check whether a newer parent has the fix with `npm view <parent> dependencies`, `go list -m -versions <module>` or the parent's release notes.

## 3. Check for breaking changes and pick the version

1. Read the release notes between the old and the new version: the package's GitHub releases, its `CHANGELOG.md`, or for Go itself the [release history](https://go.dev/doc/devel/release) and the issues of the milestone it links, for each version in between: point releases carry bug fixes too.
2. List what was removed, renamed or changed in behaviour.
3. Find what OLake uses from the package: `git grep -n '<import path or package name>'`, then the symbols those files call.
   For a transitive package, check its parents instead: how they call it, and what OLake uses from those parents.
4. For each change, say whether OLake's code reaches it, with the `file:line` that does or the reason it does not.

Write the result as a short table for the PR: change in the release notes, with the link it came from; used by OLake (`file:line` or "not used"); and what was done.

Pick the version:

1. Check the fixed release first. When it breaks something OLake uses, ask as below.
2. Then the latest stable release of the same major version. When it passes, pick it.
3. Otherwise pick the highest release between the two that passes, checking the one halfway each time.

When the package sits on a hot path (decoding, type conversion, the writers, batching), offer the user a differential test before picking: in a scratch copy, call each function OLake uses with inputs from its real call sites, save the results on the current version, and compare them on the new one. The test is never committed.
When the fixed release breaks something OLake uses, whatever the size, change nothing yet.
Tell the user what breaks (`file:line`), what the code change would be, whether a sync, stored data or a user's config would behave differently, and that the finding stays open until it is fixed.
Then ask with your question tool whether to fix it ("Fix it" or "Leave it"); no question tool: ask that as your whole reply, and stop. A break that shows only in section 5 is asked about the same way.

- Yes, and behaviour stays the same (a renamed function, a moved import): make the code change in the same PR.
- Yes, and it changes what a sync reads or writes, a stored model or a user's config: plan it with `olake-develop`.
- No: stop (rule 3).

## 4. Bump it

Bump to the version section 3 picked, in a worktree, in every place `references/pins.md` lists for that repo and language, and regenerate the lock files.
Then search for any pin left behind: `git grep -n '<old version>'`.

## 5. Verify

Run the cheap checks of `references/pins.md` for the repo and language, and the scanner that reported the finding.
The finding must be gone, and no new finding may appear.

## 6. Raise the PR

With `olake-pr`:

- Title: `fix(deps): bump <package> to <version> for <ID>`, `chore(deps): ...` for an upgrade with no finding, `fix(docker): ...` for an image.
- Description: what was vulnerable and why the chosen fix, then the breaking-change table.
- Testing: each check run, with its result, and the scanner output before and after (`npm audit` or `pnpm audit` for a Dependabot alert, which closes only after the merge).

## Next

- Commit and open the PR: `olake-pr`.
- A breaking change that needs a real code change: `olake-develop`.
