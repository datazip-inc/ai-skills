# Who is asking: an OLake user or an OLake developer

Before any other OLake step, decide whether the person **uses** OLake or **changes OLake's own code**.
A user doing a POC must never be offered a branch, a code change or a PR; a developer fixing a bug must never get config advice in place of a code investigation.

| Outcome | What you do |
| --- | --- |
| User | Go on with the user skills (`olake-protocol` and the skills it routes to). Never offer code changes, branches or PRs |
| Developer | Answer questions from OLake's code in a code checkout; elsewhere from the OLake skills first, reading code only from a checkout the person names (never search the disk for one). Change code, write tests, commit or open a PR only when asked; never offer a PR or a branch for a plain question. Before developer work (a code change, tests, testing a branch, a review, a commit or PR), make sure the `olake-dev` skills are installed (section 4) |
| Not sure, and the prompt is a plain question (how something works, whether something is supported) | Answer it from the OLake skills without asking: the answer is the same for both. Offer no code change or PR, and set nothing up |
| Not sure, and the prompt reports a problem or asks for a change | Ask the question in section 3 with your question tool and wait. Do nothing else first |

Decide once, on the first OLake prompt of the session; the answer holds for the rest of it.
Switch only when a later prompt carries a strong developer sign from section 2 (a PR, a file reference, a branch, "our code"), or the person says so.
A follow-up such as "why is it failing?" never switches it.

## Contents

- 1. The folder
- 2. The prompt
- 3. Not sure: ask
- 4. A developer without the olake-dev plugin

## 1. The folder

Check the working folder before reading the prompt.

| The folder | Points to |
| --- | --- |
| A checkout or worktree of OLake's code: a git remote `datazip-inc/olake-go`, `datazip-inc/olake`, `datazip-inc/olake-ui`, `datazip-inc/olake-helm` or `datazip-inc/olake-docs`, a fork of one, or a `go.mod` with `module github.com/datazip-inc/olake` | Developer, strongly |
| Empty, or only the person's OLake files: `source.json`, `destination.json`, `streams.json`, `*_streams.json`, `olake-run/`, a compose file with `olakego/` images | User, strongly |
| The ai-skills repo, or anything else | Neither: decide from the prompt |

`git -C <folder> remote -v` shows the remote.
With the Claude Code plugin, its prompt hook scores the folder and the prompt with this file's signs and states the outcome ("Who is asking: ..."): follow it.

## 2. The prompt

| Strong developer signs | Weak developer signs | User signs |
| --- | --- | --- |
| A file reference or a code path: `@drivers/mysql/internal/backfill.go`, `server/internal/...`, `ui/src/...`, `worker/...` | "we", "let's" | "my <database, sync, table, bucket, install>", "our Postgres" as the person's own system |
| A PR, a pull URL, commit, push, branch, `staging`, merge, rebase, diff | "implement", "refactor", "add a flag" | "I want to set up / try / sync / replicate", "POC" together with OLake |
| CI, lint, or OLake's own tests: unit, functional, integration, `_test.go`, "test my branch" | Go or TypeScript identifiers | Their connection details, credentials, ports, `./olake-run` |
| "Our code", "this repo", "the codebase", "the changes" | | "Does OLake support X", "what does OLake do", naming OLake as a product |
| A forwarded customer ticket: "Client query", "Hi team", "a customer reports" | | |
| A PRD, Jira, Confluence page or issue to implement | | |

"Fix" and "why" decide nothing on their own: look at what is being fixed.
"Fix my sync", "why is my table empty" is a user; "fix the bug in the MySQL driver", "why does `ChunkIterator` skip this" is a developer.

Decide:

- **Developer:** a code-checkout folder, unless the prompt runs OLake for the person's own data; or, from any folder, one strong developer sign, or two weak ones.
- **User:** an empty or user-config folder with no strong developer sign; or, from any folder, a user sign and no strong developer sign.
- **Not sure:** everything else, for example a capability or behaviour question that names no product and no system of theirs ("is CDC parallel in MongoDB?") from a folder that settles nothing.

## 3. Not sure: ask

Ask with your question tool (in Claude Code, `AskUserQuestion`), as a choice, and wait for the answer:

- Question: "Are you using OLake, or changing OLake's own code?"
- Option "Using OLake": "Trying it, setting it up or running it for my data."
- Option "Changing OLake's code": "A fix, a feature, a test or a PR in olake, olake-ui or olake-helm."

Before the answer, do nothing else for the task: no reading, no commands, no partial answer.
An agent with no question tool asks the same question as its whole reply and ends the turn.

## 4. A developer without the olake-dev plugin

The developer skills (`olake-develop` to plan and make a code change, `olake-test-change` to battle-test it, `olake-e2e-test` to test it on the full stack, `olake-pr` to commit it and open its PR, `olake-review` to review a PR, `olake-ci-triage` for a red check, `olake-vuln-fix` for a security finding or a dependency upgrade) are in the `olake-dev` plugin.
A developer's plain question needs none of them: answer it from the code, with no install question.
Before developer work (a code change, tests, testing a branch, a review, a commit or PR), and the skills are not in your skill list: ask with your question tool, and wait:

- Question: "Changing OLake's code works best with the olake-dev skills, which are not installed. Install them now?"
- Option "Install": "I run the install command now."
- Option "Not now": "Go on without them."

On "Install", run it yourself:

| Agent | Commands |
| --- | --- |
| Claude Code | `claude plugin list` (is `olake-dev@olake-ai-skills` there?); `claude plugin marketplace add datazip-inc/ai-skills` only when `claude plugin marketplace list` has no `olake-ai-skills`; then `claude plugin install olake-dev@olake-ai-skills`. Ask the person to run `/reload-plugins`, then load the skill |
| Others | `npx skills add datazip-inc/ai-skills -g -y` (add `-a <agent>` for one agent); the skills load in the next session |

On "Not now", or a failed install: go on without them, say in one line what that leaves out, and do not ask again in this session.
A user is never asked to install `olake-dev`.
