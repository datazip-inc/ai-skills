# Argo CD

How to sync the managed ConfigMaps and Secrets of Kubernetes mode with Argo CD, and make Argo CD show OLake's own status.
The Application settings follow from the reconciler's rules (references/behaviours.md, What GitOps never does).
The health check without its `olake.io/kind` condition was tested on 2026-11-25 with `argocd admin settings resource-overrides health`, against olake-ui v0.9.3; the condition was added after, and checked only as plain Lua.
The chart's guide (`helm/olake/docs/gitops.md`) leaves the health check as a TODO.

## Contents

- Application
- Health check
- What Argo CD shows

## Application

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: olake-config
  namespace: argocd
spec:
  project: default
  source:
    repoURL: <repository>
    targetRevision: <branch>
    path: <folder of manifests>
    directory:
      include: "*.yaml"
  destination:
    server: https://kubernetes.default.svc
    namespace: olake                  # the OLake release namespace
  syncPolicy:
    automated:
      prune: false
```

- `destination.namespace` is the release namespace: olake-ui watches no other.
- `directory.include: "*.yaml"`, or a folder that holds only the manifests: Argo CD reads every `.json` file in the path as a Kubernetes manifest, so a driver config or a discover output kept next to the YAML fails the sync.
- `prune: false`: a prune removes the ConfigMap, and the OLake entity stays, no longer managed.
- No sync waves: a job waits as `Pending` until its source, destination and streams exist.
- The OLake release is an Application of its own, synced first.
- Argo CD's default sync keeps the `olake.io/*` status annotations.
  A forced sync or a replace drops them, which is safe (references/behaviours.md, Status).

## Health check

Without a health check, Argo CD shows every ConfigMap and Secret as `Healthy`, whatever OLake says.
Add this to the `argocd-cm` ConfigMap, once for ConfigMaps and once, with the same script, for Secrets:

```yaml
data:
  resource.customizations.health.ConfigMap: |
    hs = {}
    local labels = obj.metadata.labels or {}
    if labels["olake.io/managed"] ~= "true" or labels["olake.io/kind"] == nil then hs.status = "Healthy"; return hs end
    local ann = obj.metadata.annotations or {}
    local phase = ann["olake.io/phase"]
    if phase == "Ready" then hs.status = "Healthy"
    elseif phase == "Failed" then hs.status = "Degraded"; hs.message = ann["olake.io/message"]
    else hs.status = "Progressing"; hs.message = "Waiting for OLake reconcile" end
    return hs
  resource.customizations.health.Secret: |
    <the same script>
```

The check applies to every ConfigMap and Secret Argo CD manages; the first `if` leaves `Healthy` the ones that are not manifests: those without the `olake.io/managed` label, and the Secrets of `${secrets:...}` references, which carry that label but no `olake.io/kind` and never get a phase.
Test it on the Argo CD version in use before relying on it: `argocd admin settings resource-overrides health <manifest.yaml> --argocd-cm-path <argocd-cm.yaml>`, with a manifest that carries the `olake.io/phase` annotation.

## What Argo CD shows

| OLake phase | Argo CD health | Message |
| --- | --- | --- |
| `Ready` | `Healthy` | - |
| `Failed` | `Degraded` | The `olake.io/message` annotation |
| `Pending`, or no status yet | `Progressing` | `Waiting for OLake reconcile` |

- `Synced` in Argo CD means only that the object is in the cluster; the health is OLake's result.
- An object that stays `Progressing` has no status or waits for a dependency: read its message (SKILL.md, Status).
  A streams object whose `job` matches no job ConfigMap never gets a status (references/manifests.md, Identity and names).
