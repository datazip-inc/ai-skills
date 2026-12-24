# Backward compatibility in olake-ui and the worker

Checks that an existing install keeps working after it upgrades to the change: its saved sources, destinations and jobs, their schedules and state, and a sync that is running at the time.
Neither repo has a compatibility suite, so the check is a checklist against the diff, and a live upgrade run when the checklist says so.

## 1. Checklist

Write `~/.olake-dev/work/<id>/compat-checklist.md`: every row below, each answered against the diff as "not touched" or "touched: <what the change does about it>".
A row marked "live run" that the diff touches needs section 2.

| # | What breaks an existing install | Where it lives | Check |
| --- | --- | --- | --- |
| 1 | A renamed or retyped model field: GORM AutoMigrate only adds columns, so the old column stays and the new one is empty | olake-ui `server/internal/models/`, `server/internal/database/database.go` | live run |
| 2 | A renamed column or table the worker reads with raw SQL: every sync fails | olake-helm `worker/database/job.go`, `worker/database/database.go` | live run |
| 3 | A changed table name pattern or `RUN_MODE` default: all saved data is orphaned | olake-ui `server/internal/constants/constants.go`, worker `database.go`, chart ConfigMaps | live run |
| 4 | A changed encryption format, or the server and worker copies drifting apart | olake-ui `server/internal/utils/encryption.go`, olake-helm `worker/utils/encryption.go` | live run |
| 5 | A renamed workflow or activity: existing schedules and running workflows are stranded | olake-helm `worker/temporal/worker.go`, `worker/temporal/workflow.go`; olake-ui `server/internal/services/temporal/` | live run |
| 6 | A changed workflow control flow: running workflows fail on replay, since no workflow uses `workflow.GetVersion` | olake-helm `worker/temporal/workflow.go` | live run |
| 7 | A changed `ExecutionRequest` JSON tag: schedules store the full request in their arguments | olake-helm `worker/types/executor.go`, and its copy in olake-ui | live run |
| 8 | A removed legacy path: old schedules pass a job id only, or no connector type | olake-helm `worker/utils/legacy.go`, `worker/temporal/activity.go` | live run |
| 9 | A changed schedule or workflow id format, or task queue name | olake-ui `server/internal/services/temporal/client.go`; olake-helm `worker/constants/constants.go` | live run |
| 10 | A changed internal callback route or payload: an older or newer worker cannot report back | olake-ui `server/routes/router.go` (`/internal/...`) | live run |
| 11 | A changed result line or task folder file name, or catalog flag | olake-helm `worker/utils/utils.go` (`ExtractJSONAndMarshal`), `worker/constants/constants.go`; olake-ui `server/internal/services/temporal/utils.go` | live run |
| 12 | A change to the streams migration from one streams file to two: jobs stay on the old format, and it runs in the background at startup | olake-ui `server/internal/services/etl/streams_migration.go` | live run |
| 13 | A changed chart value, template or Job pod template: `helm upgrade` fails or silently drops a part (Fusion follows the release's full name) | olake-helm `helm/olake/values.yaml`, `templates/`, `values.schema.json` | live run on kind |
| 14 | A changed `/api/v1` request or response: GitOps and outside scripts break | olake-ui `server/routes/router.go`, handlers, DTOs | review: additive only, or noted as breaking in the PR |
| 15 | A raised minimum driver version: sources on older drivers stop working | olake-ui `server/internal/constants/constants.go`, worker `constants.go` | review: say which sources it strands |
| 16 | A changed telemetry id path: every install gets a new id | olake-ui `server/internal/utils/telemetry/telemetry.go` | review |
| 17 | A removed deprecated value still read today (`global.jobMapping`, NFS storage) | olake-helm `worker/executor/kubernetes/helper.go`, `templates/NOTES.txt` | review: keep reading it, or state the removal |

## 2. Live upgrade run

One stack: what it holds before the upgrade is the reference.

1. With `olake-e2e-test`, deploy every service at the latest release (`release-tag.sh` gives each image's tag): docker compose, or kind when row 13 applies.
2. Through the API, create a source, a destination and a job with a schedule; finish one sync.
   When rows 5 to 9 apply, start one more sync and keep it running.
3. Save the reference: the API objects (`GET` of the source, destination and job), the job's state, and the destination row counts.
4. Swap only the changed services to the branch build, with the volumes kept:
   - docker compose: set the branch image in the override file and run the same `up -d` (`olake-e2e-test`, `references/docker-compose.md`, section 1); compose recreates only the changed services and keeps the volumes;
   - kind: load the branch images and `helm upgrade` with the branch values (`olake-e2e-test`, `references/kind.md`, section 6).
5. Assert, each as an asserted case of the battle script:
   - every service is healthy, and its startup and migration logs show no error;
   - the API objects match the reference;
   - test connection on the existing source passes, so its saved config still decrypts;
   - the sync that was running finishes, with no non-determinism error in the worker log;
   - the schedule fires on its own;
   - a sync from the saved state adds the new rows, with no duplicates and none lost;
   - the old job opens, is edited and saved, and syncs again.
