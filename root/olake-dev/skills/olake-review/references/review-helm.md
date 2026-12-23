# Reviewing an olake-helm PR

olake-helm has no `REVIEW.md`. Use this list; severity and the evidence rules are those of the skill.

## Important

- **The worker and the UI database.** The worker reads the UI's tables (`olake-<runMode>-*`, `worker/database/database.go`) with raw SQL (`worker/database/job.go`), uses `optionalColumn` for columns older installs lack, and writes `state.json` back (`UpdateJobState`). A column it now needs must exist in every olake-ui release it runs with.
- **Workflows.** `RunSyncWorkflow` (`worker/temporal/workflow.go`) still accepts legacy payloads through `worker/utils/legacy.go`; there is no `workflow.GetVersion`, so a change must not break a sync that started on the old worker.
- **The shared request.** `worker/types/executor.go` must match `ExecutionRequest` in olake-ui (`server/internal/services/temporal/execute.go`), JSON tags included.
- **Concurrency.** Contexts passed through, heartbeats for long activities, no goroutine left running after cancel, no shared state without a lock.
- **Chart rendering.** RBAC: each Role is bound only to the ServiceAccount that needs it (a GitOps Secrets Role must not reach the job ServiceAccount). Render the changed templates with `helm template` and read the objects.
- **Upgrade.** `helm upgrade` from the previous chart version keeps existing values working: a renamed or removed values key, or a new required key with no default, breaks users ("anyone who updates gets breaking changes").

## Nit unless it breaks a user

- **Values schema.** A new value is in `values.schema.json` with its type and limits (`cpu: -1` must fail).
- **Images.** The `olakego/ui:<tag>` and `olakego/ui-worker:<tag>` images default to `tag: latest` in `values.yaml`; a change that needs a specific image says so.
- **Generated docs.** A `values.yaml` change regenerates `OLAKE_README.md` (`make docs`); the PR Checklist says so.
- **Chart version.** No CI checks the `Chart.yaml` bump; a missing bump is a question, since some bumps come in separate PRs.
- **Cross-repo order.** A worker change that needs an olake-ui or olake change names the PRs and the order to merge them.
- **Description.** It covers every change, since it becomes the squash commit.
