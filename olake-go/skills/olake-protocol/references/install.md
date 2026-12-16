# Install a missing skill or tool

Install it yourself.
Ask the user once, naming what is missing, why the task needs it and the command you will run, for example:
"`olake-ui-gitops` is not installed. It holds the GitOps flow. Install it now with `npx skills add ...`?"
Ask only that question in that message; the task's own questions come after, from the installed skill.
On yes, run the command, check that it worked, and go on with the task.
On no, go on without it, say what that leaves out, and do not ask again in this session.
Never hand the install to the user when you can run it.
Hand it over only when it needs what you cannot do: a password prompt (`sudo`), a GUI step, or a new session.

## Skills

A skill named in [Pick the skill](../SKILL.md#pick-the-skill), or by another skill, is not in your skill list.

| You are | Command |
| --- | --- |
| Claude Code | `npx skills add datazip-inc/ai-skills -g -a claude-code -y --skill <skills>` |
| Another `SKILL.md` agent (Cursor, Codex, Copilot, Cortex Code) | `npx skills add datazip-inc/ai-skills -g -y --skill <skills>` |
| Skills read from a clone (`Skills clone:` in the project's `AGENTS.md`) | `git -C <SKILLS_DIR> pull`. Every skill is already in the clone: read it from the folder below. |
| No `npx` | Install Node.js (Tools below), or clone: `git clone --depth 1 https://github.com/datazip-inc/ai-skills <SKILLS_DIR>` after asking the user for a folder. |
| No shell | Fetch `https://raw.githubusercontent.com/datazip-inc/ai-skills/master/<folder>SKILL.md` and the files it links to. |

`<skills>` is every skill of the plugin that holds the one you need (table below), space separated:
the skills of one plugin point to each other.
A comma-separated list fails with `SKILLS_NO_MATCHING_SKILLS`.
After `npx`, load the skill with your skill tool.
An interactive Claude Code session sees a skill installed with `-g` right away; a headless run (`claude -p`) does not.
When it is not in your skill list, read its `SKILL.md` from the folder `npx` printed (`~/.claude/skills/<skill>/` for Claude Code) and follow it, with the files it links to.
Do not ask the user to restart: the next session loads it on its own.

| Plugin | `<skills>` | Folders in the repo |
| --- | --- | --- |
| `olake-go` | `olake-protocol olake-troubleshoot 'olake-driver-*' 'olake-destination-*'` | `olake-go/skills/...` |
| `olake-ui` | `olake-ui-deploy olake-ui-manage olake-ui-gitops` | `olake-ui/skills/<skill>/` |
| `olake-helm` | `olake-helm-deploy` | `olake-helm/skills/olake-helm-deploy/` |

The Claude Code plugin (`/plugin install <plugin>@olake-ai-skills`) also adds hooks and commands, but it loads only after `/reload-plugins` or in a new session.
For the task at hand, the `npx` install is enough.

## Tools

Check first (`command -v <tool>`), then install.
Prefer running a client in a container over installing it when the task needs it once: `docker exec <db container> psql ...`, or the Trino in the local Iceberg stack.

| Tool | Needed for | macOS | Linux (Debian, Ubuntu) |
| --- | --- | --- | --- |
| `docker` | every OLake run | `brew install --cask docker`, then `open -a Docker`. The user accepts the license in the window once. | `curl -fsSL https://get.docker.com \| sh` (needs `sudo`), then `sudo usermod -aG docker $USER` |
| `python3` | the skill scripts | `brew install python` | `sudo apt-get install -y python3` |
| `node` (`npx`) | installing skills | `brew install node` | `sudo apt-get install -y nodejs npm` |
| `duckdb` | counting Parquet rows | `brew install duckdb` | `curl https://install.duckdb.org \| sh` |
| `kubectl` | Kubernetes and Helm | `brew install kubectl` | `sudo snap install kubectl --classic` |
| `helm` | `olake-helm-deploy` | `brew install helm` | `curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 \| bash` |
| `kind` | a local Kubernetes cluster | `brew install kind` | `go install sigs.k8s.io/kind@latest`, or the binary from https://kind.sigs.k8s.io/docs/user/quick-start/#installation |

- No Homebrew on macOS: ask, then install it from https://brew.sh (the user types the password).
- Windows: run everything in WSL2 with the Linux commands; Docker comes from Docker Desktop.
- A command that asks for a `sudo` password: give the user the exact command to run, then check again.
- Docker installed but `docker info` fails: the daemon is not running. macOS: `open -a Docker` and wait
  until `docker info` succeeds. Linux: `sudo systemctl start docker`.

## Updates

[scripts/check_update.py](../scripts/check_update.py) says when the installed skills are behind the ai-skills `master` branch.
It prints one line with the update command, at most once a day, and nothing when the skills are current or GitHub cannot be reached.
A check that cannot finish runs again after an hour.
With the Claude Code plugin, its hook starts the check in the background on the first OLake prompt of a session, for every OLake plugin installed (`olake-ui`, `olake-helm`, `olake-dev` too).
The hook never waits for it: the line shows on the first OLake prompt of the next session.
Only `olake-go` has that hook: a user with only the other plugins updates with `claude plugin update <plugin>@olake-ai-skills` or turns on auto-update (below).
With `npx` or a clone, run it yourself when you load `olake-protocol`.

When it prints a line:

1. Ask the user once, before the task: "Your OLake skills have updates. Update now with `<command>`?"
2. On yes, run the command.
   Plugin: the update loads after `/reload-plugins` or in the next session; tell the user and go on with the task.
   `npx` or a clone: the files change at once; read the `SKILL.md` you are following again.
3. On no, go on and do not ask again that day.

Plugin users can turn on auto-update so the question does not come back.
Ask first, then add this to `~/.claude/settings.json`, merged into the keys already there (never replace the file):

```json
{
  "extraKnownMarketplaces": {
    "olake-ai-skills": {
      "source": { "source": "github", "repo": "datazip-inc/ai-skills" },
      "autoUpdate": true
    }
  }
}
```

The user can also turn it on in `/plugin`, **Marketplaces** tab, `olake-ai-skills`.
`OLAKE_SKILLS_UPDATE_CHECK=off` turns the check off.
