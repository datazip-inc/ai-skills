# Install a missing skill or tool

The user installs skills; you install tools, after one question.

## Skills

A skill named in [Pick the skill](../SKILL.md#pick-the-skill), or by another skill, is not in your skill list: it is in another OLake plugin, and the user installs that plugin.
Tell them once which plugin it is, why the task needs it, and what to run:

| Agent | The user runs |
| --- | --- |
| Claude Code | `/plugin install <plugin>`, then `/reload-plugins`. If the plugin is not found: `/plugin install <plugin> --marketplace datazip-inc/ai-skills` |
| Cursor, Codex, Copilot, Cortex Code and others | The command for their agent in https://github.com/datazip-inc/ai-skills#install |

| Plugin | Skills |
| --- | --- |
| `olake-go` | `olake-protocol`, `olake-troubleshoot`, `olake-memory-sizing`, every `olake-driver-*` and `olake-destination-*` |
| `olake-ui` | `olake-ui-deploy`, `olake-ui-manage`, `olake-ui-gitops` |
| `olake-helm` | `olake-helm-deploy` |
| `olake-dev` | `olake-e2e-test`: for developers changing OLake's own code only |

Then wait, load the skill with your skill tool and go on with the task.
Never install a skill yourself, and never read one from GitHub instead.
The one exception is `olake-dev` for a developer: you install it after the person agrees, as [who-is-asking.md](who-is-asking.md#4-a-developer-without-the-olake-dev-plugin) says.
If they would rather not install it, go on without it, say what that leaves out, and do not ask again in this session.

## Tools

Check first (`command -v <tool>`), then install it yourself.
Ask the user once, naming the tool, why the task needs it and the command you will run, for example:
"`duckdb` is not installed. It counts the rows in the Parquet files. Install it now with `brew install duckdb`?"
Ask only that question in that message; the task's own questions come after.
On yes, run the command, check that it worked, and go on with the task.
On no, go on without it, say what that leaves out, and do not ask again in this session.
Never hand the install to the user when you can run it.
Hand it over only when it needs what you cannot do: a password prompt (`sudo`), a GUI step, or a new session.

Prefer running a client in a container over installing it when the task needs it once: `docker exec <db container> psql ...`, or the Trino in the local Iceberg stack.

| Tool | Needed for | macOS | Linux (Debian, Ubuntu) |
| --- | --- | --- | --- |
| `docker` | every OLake run | `brew install --cask docker`, then `open -a Docker`. The user accepts the license in the window once. | The `apt` steps for the distribution on https://docs.docker.com/engine/install/ (need `sudo`), then `sudo usermod -aG docker $USER` |
| `python3` | the skill scripts | `brew install python` | `sudo apt-get install -y python3` |
| `duckdb` | counting Parquet rows | `brew install duckdb` | The Linux command on https://duckdb.org/install |
| `kubectl` | Kubernetes and Helm | `brew install kubectl` | `sudo snap install kubectl --classic` |
| `helm` | `olake-helm-deploy` | `brew install helm` | `sudo snap install helm --classic` |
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
A plugin from Claude's plugin directory is not checked: the directory serves its own reviewed version, which can be older than `master`.
With `npx` or a clone, run it yourself when you load `olake-protocol`.

When it prints a line:

1. Ask the user once, before the task: "Your OLake skills have updates. Update now with `<command>`?"
2. On yes, run the command, tell the user the update loads in the next session (a plugin also after `/reload-plugins`), and go on with the task.
3. On no, go on and do not ask again that day.

So that the question does not come back, the user can turn on auto-update in `/plugin`, **Marketplaces** tab, `olake-ai-skills`.
`OLAKE_SKILLS_UPDATE_CHECK=off` turns the check off.
