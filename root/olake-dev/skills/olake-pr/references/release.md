# Release sync: staging to master, merge and release

The same for olake, olake-ui and olake-helm.
Only when the user asks.
A request names how far to go; do exactly that far:

| The user says | Do |
| --- | --- |
| "raise the sync PR", "staging to master" | Steps 1 to 4 |
| "merge it" | Steps 5 and 6 on the open sync PR |
| "release it", "release v<X.Y.Z>" | Steps 1 to 9, one after the other |

Verified on olake-ui (2026-12-22, sync PR #608).
For olake and olake-helm, run `gh run list --event release --repo datazip-inc/<repo> --limit 3` once, to find the workflow that a published release starts.

## 1. Check before opening

1. The version comes from the user: never guess it, and ask for it when the request has none.
   The last release is `gh release view --repo datazip-inc/<repo> --json tagName --jq .tagName`.
2. `staging` is ahead of `master` and there is no open sync PR: `gh pr list --repo datazip-inc/<repo> --base master --head staging --state open`.
3. Every commit is signed, because `master` requires verified signatures and GitHub refuses to merge an unsigned commit:

   ```bash
   gh api repos/datazip-inc/<repo>/compare/master...staging \
     --jq '.commits[] | select(.commit.verification.verified | not) | "\(.sha[0:7]) \(.author.login) \(.commit.message | split("\n")[0])"'
   ```

   Any line: stop and tell the user which commits and who wrote them. Rewriting `staging` needs the user's approval (rule 3); bypassing the rule is the user's choice (step 5).

## 2. Open the PR

1. Head `staging`, base `master`, no new branch and no commit.
2. Title: `chore: sync staging -> master v<X.Y.Z>`.
3. Description, simple and without the template:

   ```
   Sync staging to master for v<X.Y.Z>.

   Commits since <last release tag>:

   <one line per commit: git log --no-merges --format='- %s' origin/master..origin/staging>
   ```

4. The request is the approval: open it without asking again, `gh pr create --repo datazip-inc/<repo> --base master --head staging --title "<title>" --body-file <file>`, and show the link, the title and the description.
   When the title or the description changes later, `gh pr edit <number> --repo datazip-inc/<repo> --title "<title>" --body-file <file>`.

## 3. Run the checks

1. olake-ui: the `Approve Integration Tests` job approves its own environment. olake: approve the waiting `Performance Testing` environment with the commands of section 3 of `SKILL.md`, then follow it and the compatibility tests against older releases with `gh run watch <run id> --repo datazip-inc/olake-go --exit-status`.
2. Read the checks: `gh pr checks <number> --repo datazip-inc/<repo>`.
3. A failed job: read its log, `gh run view <run id> --repo datazip-inc/<repo> --job <job id> --log-failed`.
   A job that failed on every attempt in its log (for example a Playwright `waitForSelector` timeout) is still worth one rerun, because it can be a flake: `gh run rerun <run id> --repo datazip-inc/<repo> --failed`.
   Rerun once. When the rerun fails too, stop and report the failing test and the job link.
   olake: a failed `Performance Test` job is retried and reported as section 8, steps 5 and 7, of `SKILL.md` say; any other failure is reported with its job link.
4. Wait with `gh run watch`, not with a poll loop.
5. A passed rerun is a pass, but tell the user the first run failed and with what: a flaky test is theirs to fix.

## 4. Check that GitHub allows the merge

`gh pr view <number> --repo datazip-inc/<repo> --json mergeStateStatus,mergeable,reviewDecision`.
`master` requires one approval, verified signatures and every thread resolved, and allows merge commits only.
`BLOCKED` with all checks green: the PR page names the rule, and so does `gh pr merge` (`the base branch policy prohibits the merge`).
When the cause is not clear, read the rules: `gh api repos/datazip-inc/<repo>/rules/branches/master`.
Never approve the PR yourself and never resolve someone else's thread.

## 5. Merge

Only when the user asked to merge or to release, and every check passed.
Rule 6 allows it for this one PR, and no more.

`gh pr merge <number> --repo datazip-inc/<repo> --merge`

- Use `--merge`: `master` allows no other method, and the sync PR is not squashed, unlike every other PR.
- Never add `--admin`, which skips the branch rules, unless the user's own message says to use it for this PR.
  An unsigned commit or a missing approval is the user's call: report it as step 4 says, give the options (a repo admin merges in the GitHub UI, the commits are re-signed on `staging`, or `--admin` by the user's word), and stop.
- Never merge a PR with a failed check.

Confirm: `gh pr view <number> --repo datazip-inc/<repo> --json state,mergedAt`.
A merge by the user in the UI counts the same: go on to step 6.

## 6. Check the draft release

Every merge of a sync PR makes the workflow draft a release named for the next patch version.
It can differ from the user's version.

`gh release list --repo datazip-inc/<repo> --limit 3` and `gh release view <tag> --repo datazip-inc/<repo> --json tagName,targetCommitish,isDraft,name,body`.

- No draft yet: wait a minute and look again, then report it.
- The tag, or the name, is not `v<X.Y.Z>`: stop and ask, since the tag names a published version.
- `targetCommitish` is `master`, and the notes list every commit of the sync and its PR, in the form of the last release (`gh release view <last tag> --json body --jq .body`).
- This sync is not a release on its own (the user said so): delete the draft only when the user asks for that, with `gh release delete <tag> --repo datazip-inc/<repo> --yes`.

## 7. Publish

Only when the user asked to release.
The request is the approval.

`gh release edit v<X.Y.Z> --repo datazip-inc/<repo> --tag v<X.Y.Z> --draft=false --latest`

- Every edit of a draft passes the tag again (`--tag`, or `tag_name` through the API): without it GitHub renames the draft's tag to `untagged-<hash>`, and publishing then builds images under that tag.
- olake-helm releases two things: the chart (`olake-<Chart.yaml version>`), which `release-helm.yml` publishes by itself on the merge to `master` and marks as latest, and the worker (`v<X.Y.Z>`).
  Wait for that run to finish (`gh run list --repo datazip-inc/olake-helm --workflow release-helm.yml --commit <merge commit>`), then publish the worker, so the worker release ends as latest.
  The workflow runs only when the merge changes `helm/**` (`git diff --name-only <merge commit>^1 <merge commit> -- helm`): when it does not, there is no run and nothing to wait for, so publish the worker right away.
  A chart change merged without a `Chart.yaml` version bump publishes no chart.

## 8. Follow the release workflow

Publishing starts the release workflow (`Olake UI Releaser` in olake-ui), which builds and pushes the images.

```bash
gh run list --repo datazip-inc/<repo> --event release --limit 3
gh run watch <run id> --repo datazip-inc/<repo> --exit-status
```

A failure: report the failed job and its link, and do not rerun a release job without asking.

## 9. Report

Tell the user, in a few lines: the PR link and that it merged, the release link, the workflow result with its link, and what a person still has to do (an unsigned commit, a flaky test to fix, a docs PR).
