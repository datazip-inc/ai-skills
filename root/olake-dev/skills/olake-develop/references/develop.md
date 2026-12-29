# Making the change

Rules for changing the code after the work order is approved: where to work, how tests are written, and what must pass before a commit.
Read "Every repo" and "Tests", then only the section of the repo you are changing.
Commands run from the repo root unless a line says otherwise.

## Every repo

- Work in a git worktree, so the user's checkout stays as it is: `git -C <repo path> worktree add ~/.olake-dev/work/<id>/<repo> -b <type>/<kebab-name> origin/<base>`.
  `<type>` is the change's conventional-commit type (`feat`, `fix`, `chore`, `docs`, `test`, `refactor`, `ci`).
  Work in the user's own checkout or branch only when the user says so.
- Change the layer that owns the behaviour, and nothing the work order does not list.
  A file that turns out to be needed and is not in the impact map: add it to the work order first.
- A new option keeps today's behaviour by default.
- Match the code around the change: its naming, error wrapping, logging and helpers. Search for an existing helper before writing one.
- A lint or test failure the change did not cause: report it with its exact line, and fix it in this change only when the user agrees.
- Done means: the tests of the test plan exist and pass, the repo's "Before a commit" commands pass, and each result is under Results in the work order with its command and result line.

## Tests

One test function per function under test, with every scenario as a case inside it.

- Name it after the function: `Test<Function>`, and `Test<Type><Method>` for a method. A driver's method carries the driver name: `TestPostgresGetOrSplitChunks`.
- Never `Test<Function><Case>`: a new behaviour is a new case in that function's table.
- Search for the function's existing test first (`git grep -n 'func Test<Function>'`) and add cases to it.
- A table of keyed structs, run in a loop with `t.Run`, each case with one field per line. The case name is a sentence that says what must happen.
- Test through the exported API, never an unexported helper: a path the exported API cannot reach stays untested.
- A new integration test has no single function to be named after: ask the user whether its case joins an existing test and what a new one is called.
- Use what the file and its package already use: the table's variable names, the assertion library, the fakes and the helpers. Write fakes by hand; no repo uses a mock library.
- Each case ties to a requirement of the work order, and covers the expected behaviour and the failures a user can hit. Do not add cases that test nothing new.

```go
func TestWriteFailure(t *testing.T) {
	encodeErr := errors.New("cannot encode decimal(38,9)")
	testCases := []struct {
		name    string
		err     error
		wantNil bool
	}{
		{
			name: "marks the error and keeps its message and cause",
			err:  encodeErr,
		},
		{
			name:    "nil stays nil",
			err:     nil,
			wantNil: true,
		},
	}
	for _, tc := range testCases {
		t.Run(tc.name, func(t *testing.T) {
			marked := WriteFailure(tc.err)
			if tc.wantNil {
				assert.NoError(t, marked)
				return
			}
			require.Error(t, marked)
			assert.ErrorIs(t, marked, tc.err)
		})
	}
}
```

| Repo | Table and loop names | Assertions | Fakes |
| --- | --- | --- | --- |
| olake | `testCases`, `tc` | testify `require` and `assert` | hand-written, registered where the real one is (for example a writer in `destination.RegisteredWriters`) |
| olake-ui `server/` | the file's own (`tests`, `tt` or `testCases`, `tc`) | testify; plain `t.Fatalf` in `gitops/secretref` | `fakeETL` in `reconciler/fake_etl_test.go`, controller-runtime `fake.NewClientBuilder()` |
| olake-helm `worker/` | `tests`, `tt` | plain `testing` (`t.Fatalf`, `t.Errorf`) | `fake.NewClientset` of client-go with `PrependReactor` |

## olake

Which test a change needs (the repo's `REVIEW.md`):

| Change | Test |
| --- | --- |
| Any added or changed function | Its `Test<Function>` in the test file of the function's file: `<file>_test.go` in the same folder (`backfill.go` has `backfill_test.go`) |
| Behaviour only a live database or destination shows, with cases the integration suite cannot list one by one (each chunking strategy, each catalog) | A functional test: the same kind of test function, reaching live containers |
| A path only a full sync runs | A case in the driver's integration suite, `tests/<driver>/` (`TestPostgresSync`, `TestPostgresDiscover`) |
| A new or changed type mapping | The integration test data in `tests/<driver>/testdata/` |
| A new state version | Compatibility coverage in `tests/testutils/compatibility/` |
| The Java writer | A test under `destination/iceberg/olake-iceberg-java-writer/src/test/java/` |
| A change that makes a sync hold more memory (batch, chunk or file sizes, a buffer, the Java writer) | `TestPostgresMemory` and `TestMongodbMemory` with their numbers raised in the same PR: the limits of the `olake-memory-sizing` skill rise with them. Memory that no case covers needs a case of its own |
| A change that can slow a sync (a per-record path, concurrency, batching, chunk sizes, caches, or a claimed gain) | A performance run on CI, as section 8 of the `olake-pr` skill says |

Functional tests are ordinary test functions that connect through `utils/testutils/testhandler`: each test gets its own database, dropped when it ends.
They never skip: with the container missing, the test fails and names the `make` target to start it.
Each driver has a helper package `drivers/<driver>/internal/<driver>test`; destinations use `destination/destinationtest`.

```bash
make testutils.all.start                                   # the containers unit and functional tests reach; tests never start them
go test -v -count=1 ./drivers/postgres/internal/... -run 'TestPostgresGetOrSplitChunks'
make test.build.all                                        # compiles every driver's test binary, integration and compatibility tests included
(cd destination/iceberg/olake-iceberg-java-writer && mvn -B --no-transfer-progress test)
```

Db2 tests need the IBM driver's environment: run them through `make`, not a bare `go test`.
The integration suite (`make test.integration.<driver>`) and the compatibility harness (`make test.compatibility.<driver>`) run in CI, not locally: write their cases, compile them with `make test.build.all`, and read their result on the PR.

A config field change: run `${CLAUDE_SKILL_DIR}/scripts/impact-check.py --olake <worktree> --docs <olake-docs worktree>`.
It compares the change with `origin/staging` and names each field that is in `config.go` but not in `spec.json`, the UI schema (`utils/spec/uischema.go`) or the docs page, or the other way round.
A finding that is meant (a field kept out of the UI on purpose) goes under Decisions in the work order.

Before a commit:

```bash
make gofmt
make lint          # golangci-lint, pinned by `make golangci.install`, plus the go.mod and go.work check
make gomod         # only when the lint says so or a dependency changed; commit the go.sum and go.work.sum it writes
make build
```

Rules the repo states (`AGENTS.md`, `REVIEW.md`):

- Log with `utils/logger` only; never log credentials, connection strings or record values.
- Wrap errors as `fmt.Errorf("failed to <action>: %w", err)`; mark a failure that must not be retried with `constants.ErrNonRetryable`.
- Keep the text of an existing error: retry and the skills' error tables match on it.
- JSON tags are `snake_case`, with `omitempty` on optional config.
- Start goroutines through `utils.CxGroup` or `utils.Concurrent*`, and respect context cancellation.
- Driver-specific logic stays in `drivers/<driver>/`; a package only one driver imports goes in `drivers/<driver>/internal/`.
- Values that differ per deployment go in config; protocol and format constants go in `constants/`.
- A change to how existing data is read, typed or written is gated on `constants.LoadedStateVersion`, with a new entry in `constants/state-versions.json`.

## olake-ui

Server (`server/`):

- A function's test goes in `<file>_test.go` beside its file, under `server/internal/`.
- Never run `go test ./...` in `server/` without `-skip TestDinDIntegration`: `server/tests/` holds it, with no build tag, and it starts a Docker-in-Docker stack.
- A handler, route or DTO change: run `make swagger` and commit `server/docs/`; update `api-contract.md` by hand.

```bash
cd server && go test -race -count=1 -skip TestDinDIntegration ./...
make build         # gofmt, then the server build
make swagger       # after a change to a handler's annotations or a DTO
```

Server lint runs in CI; do not run `make golangci` locally.

Frontend (`ui/`):

- The only frontend tests are the Playwright specs in `ui/tests/flows/`, run with `pnpm test` against a running stack. A change to a screen keeps its page object in `ui/tests/pages/` in step.
- CI runs one Playwright spec, `ui/tests/flows/job-end-to-end.spec.ts`, through `TestDinDIntegration`. A change that breaks its flow must update it.
- Imports use the `@/` alias beyond two levels, in the order ESLint enforces. New code is TypeScript, with function components and hooks, Tailwind, Ant Design and Phosphor icons.

```bash
cd ui && pnpm lint && pnpm format:check && pnpm build     # `pnpm lint:fix` and `pnpm format` fix what they can
```

A change to any screen needs screenshots or a recording in the PR: the `olake-pr` skill says how.

## olake-helm

Worker (`worker/`):

- Never run `go test ./...` in `worker/` without `-skip TestDinDIntegration`: `worker/tests/` holds it, with no build tag, and it starts a privileged container.

```bash
cd worker && go test -count=1 -skip TestDinDIntegration ./...
cd worker && gofmt -l . && go vet ./... && go build ./...
```

Chart (`helm/olake/`):

- A new or changed value: its `# --` comment in `values.yaml`, its entry in `values.schema.json`, and `make docs`.
  `make docs` writes `helm/olake/OLAKE_README.md`: commit it, never edit it by hand. A new top-level key also goes in a category of `OLAKE_README.md.gotmpl`.
- A template change: a case in a suite under `helm/olake/tests/` (`*_test.yaml`), and a look at the rendered result.

```bash
make lint          # helm lint
make test          # helm unittest; needs the helm-unittest plugin, installed as the repo's CONTRIBUTING.md says
make docs && make docs-check
helm template olake helm/olake -f <values file>
```

## olake-docs

Docs changes start only after the user approves them.
Which page and picture cover what: [docs-map.md](docs-map.md).

- Files are `lowercase-with-hyphens.mdx`. Pictures are `.webp` under `static/img/docs/`, named the same way.
- A changed screen replaces the picture the page shows, under the same file name.
- A behaviour change users should know about goes in the release notes for the next version.

```bash
npm ci
npm run typecheck
npm run build
```

## ai-skills

A change to OLake that a skill describes changes that skill in the same work.
The checks and the version bump are in the repo's `README.md`, under Contributing.
