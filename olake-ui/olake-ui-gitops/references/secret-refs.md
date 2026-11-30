# Secret references

A string value in a source or destination `config` can be a reference instead of the secret itself.
olake-ui fetches the value at each reconcile, tests the connection with it, and stores the resolved config in the OLake database; the value is never written back to the manifest.
Read from olake-ui v0.9.3 (`server/internal/gitops/secretref/`, `reconciler/secrets.go`, and the GitOps README).

## Contents

- Format
- Providers
- Settings
- Rotation and errors
- Setup per provider

## Format

`${<provider>:<path>[#<key>]}`

- The reference must be the whole string: `"x${env:A}"` stays a plain string.
- `#<key>` reads one key of a secret that holds a JSON object, and keeps that key's JSON type: `{"port":5432}` gives the number `5432`, `{"port":"5432"}` the string `"5432"`.
- Without `#<key>`, the whole secret is used as one string.
- References work at any depth of `config`, in objects and in arrays.
- Only source and destination configs are resolved; job and streams manifests are not.

## Providers

| Provider | Reference | Modes |
| --- | --- | --- |
| AWS Secrets Manager | `${aws-sm:<name or ARN>[#key]}` | Both |
| GCP Secret Manager | `${gcp-sm:<secret-id>[#key]}`, or `${gcp-sm:projects/<project>/secrets/<id>[/versions/<v>][#key]}` | Both |
| Azure Key Vault | `${azure-kv:<vault-name>/<secret-name>[/<version>][#key]}` | Both |
| Kubernetes Secret | `${secrets:<secret-name>#<key>}` | Kubernetes mode only |
| Environment variable | `${env:<NAME>}` | File mode only |

- `${secrets:...}` reads only Secrets in olake-ui's namespace that carry the label `olake.io/managed=true`; the Secret can come from External Secrets Operator, Sealed Secrets or the Vault Secrets Operator, with that label added.
- `${env:...}` reads any variable in olake-ui's environment.
  A changed value takes effect only after olake-ui restarts; then force a re-sync (SKILL.md).
- GCP and Azure read the latest version unless the reference pins one; to rotate, add a new version.

## Settings

All on olake-ui only: in docker compose under the `olake-ui` service's `environment`, in Helm under `olakeUI.env`.

| Variable | Use |
| --- | --- |
| `OLAKE_GITOPS_SECRETS_REFRESH_INTERVAL` | How often a `Ready` source or destination with references is checked again; a duration with a unit, such as `15m`. Default `1h`, minimum `1m`, `0` turns it off |
| `OLAKE_GITOPS_SECRETS_AWS_REGION` | Needed when AWS references use secret names; an ARN carries its own region |
| `OLAKE_GITOPS_SECRETS_AWS_ACCESS_KEY_ID`, `OLAKE_GITOPS_SECRETS_AWS_SECRET_ACCESS_KEY` | Static AWS keys, for testing only |
| `OLAKE_GITOPS_SECRETS_GCP_PROJECT` | Needed for short GCP secret ids outside GKE and GCE |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path of a mounted GCP credential file (Workload Identity Federation, or a key for testing) |
| `OLAKE_GITOPS_SECRETS_AZURE_TENANT_ID`, `_CLIENT_ID`, `_CLIENT_SECRET` | An Azure service principal, for testing only |

## Rotation and errors

- A changed secret reaches OLake without a change in git: on each refresh interval, olake-ui resolves the references again, and when the result differs from what OLake holds, it tests the connection and updates the entity.
  The update cancels the running syncs of the jobs that use it (`olake-ui-manage`, references/behaviours.md, What cancels a running sync).
- A missing secret or key, an unknown provider, or access denied makes the resource `Failed`, with the reference named in the message, never the value.
  A `Failed` resource is not checked on the refresh interval: fix the secret, then force a re-sync.
- Network errors and throttling are retried every 30 seconds as `Pending`, and turn `Failed` after 30 minutes.
- Errors from the providers:

| Message contains | Cause |
| --- | --- |
| `env references are not allowed with OLAKE_GITOPS_MODE=kubernetes` | `${env:...}` in Kubernetes mode; use `${secrets:...}` |
| `secrets references need OLAKE_GITOPS_MODE=kubernetes` | `${secrets:...}` in file mode; use `${env:...}` or a cloud provider |
| `environment variable <NAME> is not set` | The variable is not in olake-ui's environment |
| `Secret "<name>" not found in namespace <ns>, or not labelled olake.io/managed=true` | The Secret is missing, in another namespace, or not labelled |
| `key "<key>" not found in secret` | The secret has no such key |
| `secret is not a JSON object, so #<key> cannot be read` | `#<key>` on a plain-string secret |
| `unsupported secret provider` | A typo in the provider name |

## Setup per provider

The resolved values are stored encrypted only when `OLAKE_SECRET_KEY` is set (`olake-ui-deploy` references/settings.md, or `olake-helm-deploy` references/values.md).
Scope olake-ui's cloud identity to the secrets it needs: anyone who can write a manifest can reference any secret that identity can read.

### AWS Secrets Manager

Permission: `secretsmanager:GetSecretValue` on the secrets (for example `arn:aws:secretsmanager:<region>:<account>:secret:olake/*`), plus `kms:Decrypt` on a customer-managed key.
Authentication, preferred first:

1. EKS Pod Identity: associate the role with olake-ui's ServiceAccount (`kubectl -n <ns> get deploy olake-ui -o jsonpath='{.spec.template.spec.serviceAccountName}'`).
2. IRSA: annotate olake-ui's ServiceAccount with `eks.amazonaws.com/role-arn`.
   olake-ui runs as the job ServiceAccount by default, so set it in `global.jobServiceAccount.annotations`; one ServiceAccount has one role, so give it every permission it needs (S3 task storage too).
3. EC2 instance profile or ECS task role, for docker compose on AWS.
4. Access keys, for testing only.

### GCP Secret Manager

Permission: `roles/secretmanager.secretAccessor` on each secret.
Authentication, preferred first: GKE Workload Identity for olake-ui's ServiceAccount; the attached service account of a GCE VM; Workload Identity Federation from another cloud, with `GOOGLE_APPLICATION_CREDENTIALS`; a service account key, for testing only.

### Azure Key Vault

Permission: the Key Vault Secrets User role on the vault, which must use the Azure RBAC permission model.
Authentication, preferred first:

1. AKS Workload Identity: a user-assigned managed identity with a federated credential for `system:serviceaccount:<ns>:<service-account>`, the ServiceAccount annotated with `azure.workload.identity/client-id`, and the pod label `azure.workload.identity/use: "true"` through `olakeUI.podLabels`.
2. The managed identity of an Azure VM, for docker compose.
3. A service principal secret, for testing only.

### Kubernetes Secret

```bash
kubectl -n <ns> create secret generic pg-creds --from-literal=username=olake --from-literal=password='<password>'
kubectl -n <ns> label secret pg-creds olake.io/managed=true
```

Then `"password": "${secrets:pg-creds#password}"`.

A Secret made by an operator needs the label on the Secret the operator writes, not on the operator's own object.
Without it, the reference fails with `Secret "<name>" not found in namespace <ns>, or not labelled olake.io/managed=true`.
Set it in the operator's template for the target Secret; check each field against the operator version in use:

| Operator | Object | Where the label goes |
| --- | --- | --- |
| External Secrets Operator | `ExternalSecret` | `spec.target.template.metadata.labels` |
| Sealed Secrets | `SealedSecret` | `spec.template.metadata.labels` |
| Vault Secrets Operator | `VaultStaticSecret`, `VaultDynamicSecret` | `spec.destination.labels` |

```yaml
apiVersion: external-secrets.io/v1     # v1beta1 before release v0.17
kind: ExternalSecret
metadata:
  name: pg-creds
spec:
  secretStoreRef:
    name: <store>
    kind: SecretStore
  target:
    name: pg-creds
    template:
      metadata:
        labels:
          olake.io/managed: "true"
  data:
    - secretKey: password
      remoteRef:
        key: <path in the secret store>
```

- Never add `olake.io/kind` to such a Secret: with it, olake-ui reads the Secret as a source or destination manifest.
- When the operator rotates the Secret, the new value reaches OLake at the next refresh interval, or at once with a re-sync (Rotation and errors).
- The operator and olake-ui's direct cloud providers (`${aws-sm:...}` and the others) do the same job.
  Use the operator when the cluster already runs it, so olake-ui needs no cloud identity of its own; use a direct provider otherwise.

### Environment variable

In docker compose, put the value in the stack's `.env` and pass it to olake-ui only (`olake-ui-deploy` references/settings.md, GitOps file mode):

```yaml
services:
  olake-ui:
    environment:
      <<: *olakeEnv
      PG_PASSWORD: ${PG_PASSWORD:?set PG_PASSWORD in .env}
```

Then `"password": "${env:PG_PASSWORD}"`.
