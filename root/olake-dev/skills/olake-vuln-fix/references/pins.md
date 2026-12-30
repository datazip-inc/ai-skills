# Where versions are pinned, and the cheap checks

Every repo has `.github/dependabot.yml`.
olake, olake-ui and olake-helm run `.github/workflows/security-ci.yaml`: `govulncheck` (fails on any ID not in `.govulnignore`), `gosec` (`-severity=high -confidence=medium`, also fails when the code does not compile) and `trivy fs` (`HIGH,CRITICAL`, unfixed ignored).
olake-docs has no security workflow: its findings come from Dependabot alerts.

## Go

| Repo | Pins |
| --- | --- |
| olake | Every `go.mod` (the root, `drivers/*/`, `tests/*/`), the `go` and `toolchain` lines of `go.work` and `tests/go.work`, `Dockerfile` (the `golang:` builder image) |
| olake-ui | `server/go.mod`, `Dockerfile` (`golang:<version>-alpine`) |
| olake-helm | `worker/go.mod`, `worker/Dockerfile` (`golang:<version>-alpine`) |

CI reads the Go version from `go.mod` (`go-version-file`), so a Go bump needs no workflow change; `git grep -n '<old go version>'` finds every pin.

Bump a module in olake, in every module that requires it:

```bash
for m in $(git grep -l '<module>' -- '*go.mod'); do (cd "$(dirname "$m")" && go get <module>@<version>); done
make gomod        # both go.work syncs, then go mod tidy in every module; make lint checks tidy
```

In olake-ui and olake-helm: `go get <module>@<version> && go mod tidy` in `server/` or `worker/`.

Checks:

```bash
go build ./...                                  # in every module in olake
make lint                                       # olake: golangci-lint and the tidy check; olake-ui and olake-helm: CI runs lint
go vet ./...                                    # olake-ui server/, olake-helm worker/
go test -count=1 <packages that import the bumped module>   # only packages that need no containers
govulncheck ./...                               # go install golang.org/x/vuln/cmd/govulncheck@latest
make trivy                                      # olake; elsewhere: trivy fs --severity HIGH,CRITICAL --ignore-unfixed .
```

Not in olake: `make test.unit`, which needs the containers of every driver running.
Not in olake-ui and olake-helm: `go test ./...` in `server/` or `worker/`, which runs `TestDinDIntegration`.

## JavaScript and TypeScript

| Repo | Pins | Overrides |
| --- | --- | --- |
| olake-ui `ui/` (pnpm) | `ui/package.json`, `ui/pnpm-lock.yaml` | `overrides:` in `ui/pnpm-workspace.yaml`, written `pkg@major: range` with the advisory ID in a comment |
| olake-docs (npm) | `package.json`, `package-lock.json` | `overrides` in `package.json`, keyed `"pkg@range": "version"` (`"parse5@^7": "8.1.1"`); Docusaurus packages move together, as one version |

olake-ui's trivy scan reads `ui/pnpm-lock.yaml` too.

Checks:

```bash
# olake-ui, in ui/
pnpm install --frozen-lockfile && pnpm lint && pnpm format:check && pnpm build && pnpm audit
# olake-docs
npm ci && npm run typecheck && npm run og-images -- --check && npm run build
npm ls <pkg>                                    # the new version everywhere
```

Not in olake-ui: `pnpm test`, which is Playwright against a running stack.
`npm audit` and `pnpm audit` list every open advisory: compare their output before and after the bump.

## Java (olake)

`destination/iceberg/olake-iceberg-java-writer/pom.xml`:

- Its policy comment at the top: declare only what the writer uses, never pin a transitive dependency, clear a CVE by upgrading its parent; a shaded copy no pin can reach goes in the writer's `.trivyignore` with the reason.
- Versions are properties near the top, and `dependencyManagement` holds the `jackson-bom` and the `parquet-jackson` pin.
- The writer's own `.trivyignore` is in its folder; CI's `trivy-java` job builds the shaded jar and scans it.

Checks:

```bash
cd destination/iceberg/olake-iceberg-java-writer
mvn -B dependency:tree -Dincludes=<group>:<artifact>          # who pulls it, before and after
mvn -B test
mvn -B -q clean package -DskipTests                            # the jar `make iceberg.jar` builds for the image
trivy rootfs --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore target/
```

## OS packages in images

| Repo | Image |
| --- | --- |
| olake | `Dockerfile` runtime `eclipse-temurin:<version>-jre-noble`, `apt-get upgrade` in the runtime stage |
| olake-ui | `Dockerfile` runtime `alpine:<version>`, node builder `node:<version>-alpine` |
| olake-helm | `worker/Dockerfile` runtime `alpine` |

CI's trivy scans the files, not the images; check an image fix with `docker build` and `trivy image <tag>`.
