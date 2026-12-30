---
name: olake-pr
description: "For OLake's own developers: commit a code change and open or update its pull request in olake, olake-ui, olake-helm, olake-docs or ai-skills, with the repo's title rule, its PR template and screenshots for UI changes. Use for 'commit this', 'raise the PR', 'update the PR description'."
metadata:
  status: experimental
  verified: "2026-12-22, olake staging, olake-ui staging, olake-helm staging, olake-docs master"
---

# Commit and open an OLake PR

Commits a finished change and opens its pull request the way each OLake repo expects, then keeps the PR true to its latest commit.
Only for someone changing OLake's code: a user goes to `olake-protocol`, and when it is unclear which, follow `references/who-is-asking.md` of the `olake-protocol` skill (`olake-go` plugin).
Planning and making the change is `olake-develop`; this skill starts when there is a change to commit.

## Rules

1. Ask before each commit, each push, each PR and each change on GitHub, with your question tool ("Approve" or "Change"), showing exactly what will be written; no question tool: ask that as your whole reply, and stop.
   One approval covers one action. Two exceptions: a release sync PR the user asked for is opened, merged and released as far as the request says, and its performance tests started, without asking again (section 7), and a performance run is approved once as a whole (section 8).
2. The user is the only author: no `Co-Authored-By`, no "Generated with" line, no mention of an agent or a tool, in a commit, a PR or a comment.
3. Never amend, squash, rebase, reset or force-push without asking. Never commit to the base branch.
4. Commit only the change: no secrets, no local config, no file the work did not need.
5. Say only what was done: a test that was not run stays unticked and says where it runs.
6. Approve a CI environment (`integration_tests`, `ai-code-review`) only on a PR the user opened or is reviewing, and only after asking, as rule 1 says. Never on any other PR, even with the permission.
   Check first that the user can approve it (`current_user_can_approve` in `pending_deployments`); when not, say who can, and stop.
   Never resolve a review thread: whoever opened the thread resolves it.
7. Merge only when the user's own message asks to merge that PR, and only these:
   - The release sync PR, the user's own included: section 7.
   - A PR the user reviews and did not open: `gh pr merge <number> --repo datazip-inc/<repo> --squash`, only when every required check passed, the required reviews approve and GitHub shows no conflict; otherwise report what blocks it and stop.

   Never merge any other PR the user opened, even when asked: the user merges their own PRs.
   Check who opened it and who reviews: `gh api user --jq .login` and `gh pr view <number> --repo datazip-inc/<repo> --json author,reviewRequests,reviews`.
   Never use `--admin` on a merge unless the user's own message says to.

## Repos

| Repo | GitHub | PRs go to | PR template | Title checked by CI |
| --- | --- | --- | --- | --- |
| olake | `datazip-inc/olake-go` | `staging` | yes | yes |
| olake-ui | `datazip-inc/olake-ui` | `staging` | yes | yes |
| olake-helm | `datazip-inc/olake-helm` | `staging` | yes | no |
| olake-docs | `datazip-inc/olake-docs` | `master` | no | no |
| ai-skills | `datazip-inc/ai-skills` | `master` | no | no |

A PR into `master` of olake, olake-ui or olake-helm is only the release sync from `staging` (section 7), opened when the user asks for one.
PRs are squash-merged: the PR title becomes the commit on the base branch. The release sync PR is the exception: `master` allows merge commits only.

A stacked PR, one that builds on another open PR, goes to that PR's branch instead of the table's base:
its branch is made from the earlier PR's branch, and its description starts with `Stacked on #<number>: merge that first.`
When the earlier PR merges, GitHub moves the stacked PR to the base, and its branch may be rebased on it: run `git fetch` and work from the branch on GitHub before the next commit.

## 1. Before the commit

1. The branch is `<type>/<kebab-name>`, made from `origin/<base>` (from the earlier PR's branch for a stacked PR), and is not the base branch.
   On the base branch: ask to create the branch and move the change to it.
2. The change is tested before any commit:
   - With a work order, its `## Test evidence` block from `olake-test-change` is there, and its change id matches the tree now (computed again with the commands of `olake-test-change` section 4); every test of its test plan has passed on this exact change, the full stack with `olake-e2e-test` included when the plan lists it, and each requirement has its result under Results.
   - Without one, the tests of every package the change touches have passed, with the commands of `references/develop.md` in `olake-develop`.
   - The integration suite and the olake compatibility harness run in CI, not before the commit: after the push, approve `integration_tests` and start the harness (`compatibility-olake.md` of `olake-test-change`, "On CI, after the push"); their boxes stay unticked until they pass.
   - A test that fails or was not run: stop, and tell the user; commit only when the user says so, and say it in the PR.
3. The repo's "Before a commit" commands of `references/develop.md` have passed on this exact change; run them now when they have not.
4. Read `git status --short` and `git diff --stat`. A file that is not part of the change: leave it out and say so.
5. With a work order (`~/.olake-dev/work/<id>/work-order.md`): every file of this repo in its impact map is in the diff, or the work order says why not.
6. Self-review: read `git diff origin/<base>` as a reviewer would, with sections 2 and 4 of `olake-review` and its checklist for this repo; the work order, or the user's request without one, is the stated intent.
   Write only Important, Nits, Tests and what the diff should have touched (section 6 of `olake-review`); CI, battle and description wait for the PR.
   Fix each Important finding before the commit, then start again from step 2: the tests and commands that passed before the fix do not cover it.
   Stop after a round with none, or after two rounds, and tell the user what is left; the last fix is tested too.

## 2. Commit

One line: `<type>(<scope>): <subject>`.

- `<type>`: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `build`, `ci`, `perf` or `revert`. The commit hook of olake and olake-ui rejects anything else.
- `<scope>`: optional, the area changed, as the repo's history uses it (`mysql`, `cdc`, `kafka`, `parquet`, `telemetry`, `jobs`, `helm`, `worker`). Check with `git log origin/<base> --format=%s -20`.
- `<subject>`: lower case, imperative, what the change does for the user of the code, no full stop.
- A breaking change: `<type>(<scope>)!: <subject>`.

One commit per logical change. Add a body only when the subject cannot carry the reason.
Show the subject and `git diff --cached --stat`, ask, then commit.

## 3. Push and open the PR

1. Title: the conventional-commit line of the whole change.
2. Description: read the template GitHub shows, from the repo's default branch, every time, and fill it:
   `gh api graphql -f query='query{repository(owner:"datazip-inc",name:"<repo>"){pullRequestTemplates{filename body}}}' --jq '.data.repository.pullRequestTemplates[].body'`
   - Keep its headings and their order; remove its comments.
   - Description: what the PR does and why, in a few plain lines, plus an example only when it makes the change clearer (a config, a command, an output). Never a list of changed files or of edits per file: the diff shows those. `Fixes #<issue>` only with a real issue; otherwise remove the line.
   - Jira ticket, for a datazip developer (`git config user.email` ends in `@datazip.io`): a line `Ticket: OL-<number>` under Description, with a key for each ticket the change is for.
     Jira and olake-jira-bot link the PR to each one, and the Jira Ticket Check of olake and olake-ui fails a datazip developer's PR that names none.
     There is no need to name extra tickets, ones the change is not for. A developer can add more keys by hand when they need them; keep those keys.
     - Find the tickets in Jira, which every datazip developer connects to their agent: each Story, Bug or Adoption issue of the OLake GO space (`OL`) that the change works on, from the request, the work order, the branch and the GitHub issue it fixes. Name each one relevant enough to link, and ask when unsure.
     - When none is, name the current quarter's Ad hoc epic, the epic titled `Ad hoc Q<quarter> <year>`, Q1 being January to March. In Q1 2027 that is `project = OL AND type = Epic AND summary ~ "\"Ad hoc Q1 2027\""`.
     - Jira not connected: ask the developer to connect it or to give the key, with your question tool; no question tool: ask that as your whole reply, and stop.
   - Type of change: keep the options that apply, ticked, and delete the rest.
   - How Has This Been Tested: replace "Scenario A" and "Scenario B" with one checkbox per real run, each with its command and result (`go test ./drivers/mysql/internal/...`: 14 passed). With a work order, name the requirement each run covers, and add what `olake-test-change` gives for the PR: the case table cut to case, expected and result, staging failing first for a fix, the compatibility result, and the state-version entry.
   - Screenshots or Recordings: section 4 for a UI change; "Not a UI change" otherwise.
   - Documentation (olake): the olake-docs PR link, or the N/A box.
   - Checklist (olake-helm): tick only what was done.
   - Related PR's: the PRs of the same change in the other repos, and the order to merge them.
   - A repo without a template (olake-docs, ai-skills): two sections, Description and Testing, written the same way.
3. Write the description to a file in the work folder, show the title, the description and `git log origin/<base>..HEAD --oneline`, and ask.
4. On approval:

   ```bash
   git push -u origin <branch>
   gh pr create --repo datazip-inc/<repo> --base <base, or the earlier PR's branch> --head <branch> --title "<title>" --body-file <file>
   ```

   olake-helm asks for a draft first: add `--draft`, and mark it ready when the user says so.
5. A change across repos: once every PR is open, add the others' links and the merge order to each description.
6. Tell the user the PR links and what waits: the CLA when its check asks, and the integration tests of olake, olake-ui and olake-helm, which run only after someone approves the `integration_tests` environment.
   Offer to approve it, as rule 6 allows. On a yes:

   ```bash
   gh run list --repo datazip-inc/<repo> --branch <branch> --status waiting --json databaseId,name   # the waiting run
   gh api repos/datazip-inc/<repo>/actions/runs/<run id>/pending_deployments --jq '.[] | "\(.environment.id) \(.environment.name)"'
   gh api -X POST repos/datazip-inc/<repo>/actions/runs/<run id>/pending_deployments \
     -F 'environment_ids[]=<environment id>' -f state=approved -f comment="Approved for <branch>"
   ```
   With a work order, record each PR link under Progress.

## 4. UI changes

A change to any screen of the OLake UI carries proof in the PR, under "Screenshots or Recordings":

- A screenshot of each changed screen, in the state that shows the change; for a changed screen, the same view before and after. A recording when the change is a flow or an interaction.
- While a test stack is still running: its address (`http://localhost:8000` on docker compose), the login, and the numbered steps a reviewer follows to see the change. Say that the stack is local and until when it stays up.

Take them yourself from the running stack, with a browser tool you have, or with Playwright in `ui/` (the login steps are in `ui/tests/setup/auth.setup.ts`).
No stack is running: start one with `olake-e2e-test` first.
Save them in the work folder, named after the screen.

`gh` cannot upload a picture into a PR description: attaching one needs a browser tool, which opens the PR page and adds the picture there.
Without one, ask with your question tool whether to set one up ("Set up a browser tool" or "Skip screenshots"); no question tool: ask that as your whole reply, and stop.

- Set up: name the browser tool your agent supports (in Claude Code, the Claude in Chrome extension or the Claude desktop app's built-in browser), wait until the user says it is ready, then attach the pictures.
- Skip: leave the pictures out, keep the stack address and steps, and write "Screenshots not attached" in the section.

A screen that olake-docs shows as a picture also gets the new picture in the olake-docs PR.

## 5. Keep the PR current

A PR's description must match its latest commit.
A later commit goes through section 1 first, tests included. A commit made for a changed requirement also follows `olake-develop` step 5.4.
After every later commit on a PR branch, before the push:

1. Read the description again: `gh pr view <number> --repo datazip-inc/<repo> --json body --jq .body`.
2. Update what the commit made stale: what changed, how it was tested and with what result, the screenshots of screens it changed, the related PRs and the merge order.
3. Check the other places that state facts about the change: the olake-docs PR, the repo's own docs, and the work order.
4. Show the commit and the updated description together, ask, then push and run `gh pr edit <number> --repo datazip-inc/<repo> --body-file <file>`.

Check: the title matches `<type>(<scope>): <subject>`; every template heading is still there; a datazip developer's PR names its Jira ticket; every ticked box has a result; no line names an agent; a UI change has its pictures, or says "Screenshots not attached".

## 6. Review comments

One commit per review comment, so each thread points at exactly the change that answers it.

1. List the open threads: `gh api graphql -f query='query{repository(owner:"datazip-inc",name:"<repo>"){pullRequest(number:<number>){reviewThreads(first:100){nodes{id isResolved comments(first:1){nodes{databaseId path line body}}}}}}}'`.
2. For each unresolved thread, check the comment against the code. Not valid: draft a reply that says why, with the code that shows it, and change nothing.
3. Valid: make the fix with `olake-develop`, then commit only that fix, through section 1, with a subject that says what changed (`fix(mysql): close the binlog reader on cancel`).
4. Show each commit with the reply drafted for its thread, ask, then push and update the description (section 5).
5. Reply on the thread, naming the commit, and leave the thread open: whoever opened it resolves it.

   ```bash
   gh api repos/datazip-inc/<repo>/pulls/<number>/comments/<comment databaseId>/replies \
     -f body="Fixed in <full commit sha>: <one line on what changed>."
   ```

## 7. Release sync: staging to master

The same for olake, olake-ui and olake-helm, opened only when the user asks for one.
The steps from the sync PR to a published release, with their commands, are in `references/release.md`: read it before the first one.
A request goes as far as it names: raise the PR, merge it, or release it.
Title `chore: sync staging -> master v<X.Y.Z>`; the version comes from the user, never guessed.
In olake, a failed performance job is retried and reported as section 8, steps 5 and 7, say.

## 8. Performance test run (olake)

A change that can slow a sync (a per-record path, concurrency, batching, chunk sizes, caches, or a claimed gain) gets a performance run before its PR is ready.
In olake, the performance tests run only on a PR from `staging` to `master`, so the run uses a temporary PR:

1. Ask once, for the whole run: the branch, its push, the draft PR, approving its CI environments, and closing the PR and deleting the branch when the run passes.
2. Make the branch `perf-test/<change branch>` from the change branch.
   In `.github/workflows/tests.yml`, set the `performance-tests` job's `if:` to `github.event_name == 'pull_request'`, and commit only that: `ci: run the performance tests on this branch`.
3. Open a draft PR into `staging`: title `test: performance run for <change branch> (DO NOT MERGE)`, description `DO NOT MERGE: runs the performance tests for <change PR or branch>; closed when they pass.`
4. Approve its waiting environments, `integration_tests` and then `Performance Testing`, with the commands of section 3.
5. Follow the run: `gh run watch <run id> --repo datazip-inc/olake-go --exit-status`. Only the `Performance Test` jobs (mysql, postgres) decide the result.
   A run passes when each phase reaches 90% of the average RPS of the last runs on `staging`; the job log shows each RPS.
6. Pass: comment the RPS per driver and phase on the change's PR, close the draft PR, and delete its branch.
7. Fail: when the change cannot slow the path that failed (it does not touch it), treat it as noise and rerun the failed jobs once, `gh run rerun <run id> --failed --repo datazip-inc/olake-go`.
   Report both runs to the user. Otherwise, or when the rerun fails too, report the RPS against the threshold with the job link, and leave the draft PR open for the user.

## Next

- A review asks for a code change: section 6.
- A check on the PR is red: `olake-ci-triage`.
- Review someone's PR, or this one before people do: `olake-review`.
- Battle-test the change again after a fix: `olake-test-change`.
