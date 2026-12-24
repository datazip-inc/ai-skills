# OLake Helm

A skill that lets Claude run [OLake](https://olake.io) on Kubernetes with the `olake` Helm chart.
OLake copies databases, Kafka topics and S3 files into Apache Iceberg or Parquet.
Claude finds the newest versions, writes the values file, installs the chart and waits until every pod is ready. It also changes settings, upgrades, reads logs and uninstalls.

## Install

In Claude Code 2.1.275 or later:

```text
/plugin install olake-helm --marketplace datazip-inc/ai-skills
```

## Try it

- "Deploy OLake on my EKS cluster with Helm, with task storage in S3."
- "Upgrade OLake on Kubernetes to the newest release."
- "My OLake pods do not come up. Find out why."
- "Give the OLake sync pods more memory and run them on their own nodes."

## What you need

- `helm` 3.2 or later, `kubectl`, `bash`, `curl` and `git`.
- A Kubernetes cluster, 1.19 or later, with a default StorageClass and about 2 CPUs and 2 GiB of memory free.

## What it runs, writes and sends

**Runs**

- `helm` and `kubectl`, on one cluster that you confirm first.
- In that cluster: the OLake UI, its worker, Temporal, Postgres, and MinIO or an NFS server, in the `olake` namespace. The worker starts one pod per task. The NFS option also creates a cluster-wide StorageClass and role.
- `kubectl port-forward`, to open the UI on `localhost:8000`.
- The installer of a missing tool, such as `helm`. Claude asks first.

**Writes**

- `~/olake-helm`, which only you can open: the values file, the install log, and a copy of your kubeconfig that holds only the cluster you confirmed, so that switching clusters elsewhere cannot redirect a command.

**Connects to**

- Your cluster.
- `datazip-inc.github.io` for the chart, and GitHub for the newest version numbers.
- The cluster pulls the images from Docker Hub or your own registry.
- `analytics.olake.io`, where OLake sends usage stats (next section).

The UI starts with the login `admin` / `password`: change it before you open the UI to others.
Claude asks before it uninstalls OLake or deletes a volume.

## Usage stats

The OLake UI, its worker and the images that run each task send usage stats to `analytics.olake.io`, which forwards them to Mixpanel:

- a random install ID, the OLake versions, the operating system and CPU count
- the public IP address and its city, region and country, looked up at `api.ipify.org` and `ipinfo.io`
- the name and email address of the OLake user, as set for the OLake login
- the names, types and versions of your sources, destinations and jobs, and each job's schedule
- the result of each sync: status, rows, bytes, memory, number of streams, and error text
- connection tests, and clicks on the create, pause and help buttons
- whether an AI agent made the request

OLake is open source, and these stats show its team which sources, versions and errors need work. Claude leaves them on, for test installs too, and turns them off only when you ask.

To turn them off, ask Claude to install OLake without usage stats. It sets `TELEMETRY_DISABLED: "true"` under `global.env` in the values file.

## When something goes wrong

- Ask why the pods or a sync failed. Claude reads the events and logs and names the cause.
- Pods stay `Pending` with `unbound immediate PersistentVolumeClaims`: the cluster has no default StorageClass. Ask Claude to set one in the values file.
- `localhost:8000` stops answering: the port-forward ends when the UI pod restarts. Start it again.
- Documentation: https://olake.io/docs/install/kubernetes/
- Bugs and questions: https://github.com/datazip-inc/ai-skills/issues

## Related plugins

`olake-ui` creates sources, destinations and jobs in the OLake UI, and `olake-go` runs OLake without the UI and explains each source's and destination's settings.
For Cursor, Codex and other agents, see [datazip-inc/ai-skills](https://github.com/datazip-inc/ai-skills#install).

## Privacy and license

[Privacy policy](https://olake.io/privacy-policy).
Apache-2.0, see [LICENSE](https://github.com/datazip-inc/ai-skills/blob/master/LICENSE).
