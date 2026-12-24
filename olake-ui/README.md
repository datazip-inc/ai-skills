# OLake UI

Skills that let Claude set up and use the OLake UI, the web app of [OLake](https://olake.io).
OLake copies databases, Kafka topics and S3 files into Apache Iceberg or Parquet, and the UI is where you create its sources, destinations and jobs and follow each run.
Claude installs the UI with docker compose, works in it through its API, and can keep your sources and jobs as files in git.

## Install

In Claude Code 2.1.275 or later:

```text
/plugin install olake-ui --marketplace datazip-inc/ai-skills
```

## Try it

- "Install the OLake UI on this machine with docker compose."
- "Create a job in the OLake UI from my Postgres to Iceberg and run it."
- "Why did my last OLake job fail?"
- "Manage my OLake sources and jobs from git."

## What you need

- Docker with compose v2, `bash`, `curl`, `git` and `python3`.
- Port 8000 free on the machine.
- To manage OLake from git on Kubernetes: `kubectl` and an OLake install, which the `olake-helm` plugin can do.

## What it runs, writes and sends

**Runs**

- The OLake UI stack in Docker: the UI, its worker, Temporal and Postgres. The UI and the worker use your machine's Docker socket to start one container per task, so they can start any container on it.
- A script that waits until the stack is up, and one that calls the UI's API.
- `kubectl`, only when you manage OLake on Kubernetes from git.
- The installer of a missing tool, such as Docker. Claude asks first.

**Writes**

- The stack's compose files, settings and data, in `~/olake` or the folder you choose.
- API requests and the login session, in `~/olake/api`, which only you can open. The requests hold the passwords of your sources and destinations. To keep those out of the chat, type them into the UI yourself.
- The files you keep in git. They name your secrets and hold no passwords.

**Connects to**

- The OLake UI, on `localhost:8000` or the address you give.
- GitHub, for the newest OLake version numbers and the compose file of that version.
- Docker Hub or your own registry, for the images.
- `analytics.olake.io`, where OLake sends usage stats (next section).

The UI starts with the login `admin` / `password`: change it, and keep port 8000 off the public internet.
Claude asks before it deletes a job, clears a destination or deletes the stack's data.

## Usage stats

The OLake UI, its worker and the images that run each task send usage stats to `analytics.olake.io`, which forwards them to Mixpanel:

- a random install ID, the OLake versions, the operating system and CPU count
- the public IP address and its city, region and country, looked up at `api.ipify.org` and `ipinfo.io`
- the name and email address of the OLake user, as set for the OLake login
- the names, types and versions of your sources, destinations and jobs, and each job's schedule
- the result of each sync: status, rows, bytes, memory, number of streams, and error text
- connection tests, and clicks on the create, pause and help buttons
- whether an AI agent made the request

OLake is open source, and these stats show its team which sources, versions and errors need work. Claude leaves them on, for test stacks too, and turns them off only when you ask.

To turn them off, ask Claude to install OLake without usage stats. It sets `TELEMETRY_DISABLED: "true"` for the UI and the worker in `compose.override.yml`.

## When something goes wrong

- Ask why the install or the job failed. Claude reads the logs of the failed step and names the cause.
- `localhost:8000` shows another app: another process holds the port. Ask Claude to use another one.
- Everything is gone after an upgrade: the stack started from another folder. Start it from the folder you installed it in.
- Documentation: https://olake.io/docs/install/olake-ui/
- Bugs and questions: https://github.com/datazip-inc/ai-skills/issues

## Related plugins

`olake-go` runs OLake without the UI and explains each source's and destination's settings, and `olake-helm` runs OLake on Kubernetes.
For Cursor, Codex and other agents, see [datazip-inc/ai-skills](https://github.com/datazip-inc/ai-skills#install).

## Privacy and license

[Privacy policy](https://olake.io/privacy-policy).
Apache-2.0, see [LICENSE](https://github.com/datazip-inc/ai-skills/blob/master/LICENSE).
