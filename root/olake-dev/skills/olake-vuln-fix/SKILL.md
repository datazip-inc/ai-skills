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
A bump whose breaking change reaches the sync path, a stored model or a user's config is a real code change: plan it with `olake-develop` instead.

## Rules

1. Keep it small: one PR per request, the smallest version that fixes each finding, no other changes. Findings in the same repo and ecosystem can share a PR; its title names every ID.
2. Run only the cheap checks of `references/pins.md`. Never run the integration suites, Docker-in-Docker, Playwright or olake's `make test.unit`: CI runs them.
3. An ignore entry (`.trivyignore`, `.govulnignore`) only when no fixed version exists or the code is not reachable, with the reason and the date on the line above it. Remove an ignore entry the bump makes stale.
   A Dependabot alert with no fix is dismissed with its reason only after the user approves (`olake-pr` rule 1).
4. Never switch branches or edit the user's checkouts: work in a git worktree from `origin/<base>`, as `olake-develop` section 6 says.
5. Set `TELEMETRY_DISABLED=true` on every OLake run and container.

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
| Transitive dependency | Bump the parent that pulls it when a fixed parent exists; otherwise an override (pnpm, npm) or a pin (Go `go.mod`, Maven `dependencyManagement`). With several parents, handle each: bump those that have a fixed release, and let the override cover the rest |
| The fix is a major version outside every parent's range | An override that forces the major; section 4 then checks it against each parent (module format, removed APIs) |
| Copy shaded inside a jar | Bump the jar that shades it; when no version of it ships the fix, an ignore entry with the reason (rule 3) |
| OS package in an image | Upgrade the package or the base image in the `Dockerfile` |
| No fixed version anywhere | An ignore entry with the reason, and tell the user |

Find the parent of a transitive package with `go mod why -m <module>`, `pnpm why <pkg>`, `npm explain <pkg>` or `mvn dependency:tree -Dincludes=<group>:<artifact>`.
Check whether a newer parent has the fix with `npm view <parent> dependencies`, `go list -m -versions <module>` or the parent's release notes.

## 3. Bump it

Make the change in a worktree, in every place `references/pins.md` lists for that repo and language, and regenerate the lock files.
Then search for any pin left behind: `git grep -n '<old version>'`.

## 4. Check for breaking changes

1. Read the release notes between the old and the new version: the package's GitHub releases, its `CHANGELOG.md`, or for Go itself the point-release notes (point releases are security fixes only).
2. List what was removed, renamed or changed in behaviour.
3. Find what OLake uses from the package: `git grep -n '<import path or package name>'`, then the symbols those files call.
   For a transitive package, check its parents instead: how they call it, and what OLake uses from those parents.
4. For each change, say whether OLake's code reaches it, with the `file:line` that does or the reason it does not.

Write the result as a short table for the PR: change in the release notes, used by OLake (`file:line` or "not used"), and what was done.
A reachable breaking change is fixed in the same PR when it is small; otherwise stop and tell the user (see the top of this skill).

## 5. Verify

Run the cheap checks of `references/pins.md` for the repo and language, and the scanner that reported the finding.
The finding must be gone, and no new finding may appear.

## 6. Raise the PR

With `olake-pr`:

- Title: `fix(deps): bump <package> to <version> for <ID>`, `chore(deps): ...` for an upgrade with no finding, `fix(docker): ...` for an image; the Jira key when the repo's CI asks for one.
- Description: what was vulnerable and why the chosen fix, then the breaking-change table.
- Testing: each check run, with its result, and the scanner output before and after (`npm audit` or `pnpm audit` for a Dependabot alert, which closes only after the merge).

## Next

- Commit and open the PR: `olake-pr`.
- A breaking change that needs a real code change: `olake-develop`.
