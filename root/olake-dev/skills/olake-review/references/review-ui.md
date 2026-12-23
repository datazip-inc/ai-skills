# Reviewing an olake-ui PR

olake-ui has no `REVIEW.md`. Use this list; severity and the evidence rules are those of the skill.

## Important

- **Stored models.** GORM `AutoMigrate` (`server/internal/database/database.go`) only adds columns: a renamed, retyped or dropped field breaks existing installs, and the olake-helm worker reads these tables with raw SQL (`worker/database/job.go` in olake-helm).
- **Workflows and schedules.** A Temporal workflow or activity change has no `workflow.GetVersion` anywhere: a running sync started on the old code must still finish. Schedules keep the `ExecutionRequest` they were created with (`server/internal/services/temporal/client.go`), and `UpdateSchedule` replaces it only when new args are passed.
- **The shared request.** `ExecutionRequest` is defined twice: `server/internal/services/temporal/execute.go` here and `worker/types/executor.go` in olake-helm. A field or JSON tag changed on one side only is Important, and the two PRs need a merge order.
- **Secrets.** Saved configs are encrypted (`server/internal/utils/encryption.go`, `OLAKE_SECRET_KEY`); a new secret field must be encrypted and redacted (`server/internal/utils/redact/`), including quoted values inside JSON logs.
- **Access.** A handler reads the `projectid` it is given and returns only that project's objects, like `GetJob` does; an error is never dropped (`x, _ :=`).
- **Older versions.** A query or feature that needs a newer Temporal, compose file or CLI than the installs in use (for example `STARTS_WITH` needs Temporal 1.23.0).
- **Compose.** `docker-compose.yml` changes keep existing volumes, ports and environment names working on `up -d`.

## Nit unless it breaks a user

- **Behaviour.** Click the changed screens on a running stack or read the screenshots: a form that resets a choice the user made, a mode forced on every schema change.
- **Scope.** Code the UI never calls (an endpoint nothing uses) or work beyond what the issue or PRD asks.
- **Conventions.** Constants instead of literals, the existing helpers and hooks, TanStack Query's `isPending`, API calls only in the service layer, imports through `@/`.
- **API contract.** A handler or DTO change regenerates `server/docs/` with `make swagger` and updates `api-contract.md` by hand (no CI checks it), the frontend types and services, and the Playwright page objects in `ui/tests/pages/`.
- **agent-notes.** A user-visible limitation or by-design behaviour gets an `agent-notes/` entry.
