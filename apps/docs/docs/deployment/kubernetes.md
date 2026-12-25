---
sidebar_position: 2
---

# Kubernetes Deployment

The supported way to run Prahari on Kubernetes is the Helm chart shipped at [`infra/helm/prahari/`](https://github.com/dramitsinghindia/Prahari/tree/main/infra/helm/prahari) in the repo. It deploys the CORE services (api, ingest, enrichment, alert-fusion, agents, actions, connectors, threatintel, realtime, web, ueba) and the LLM gateway, with Kafka as a StatefulSet and optional bundled Postgres and Redis via subcharts. Honeytokens, purple team and the MCP server are optional components, and so are the Slack bot, the Teams bot, the escalation bridge and the osquery TLS server under `optionalServices`; all of these are off by default.

## Helm chart (in-repo)

```bash
git clone https://github.com/dramitsinghindia/Prahari.git
cd Prahari

# The chart depends on the Bitnami postgresql and redis charts. A clean
# machine has no repository definitions, so `helm dependency update` fails
# with "no repository definition for https://charts.bitnami.com/bitnami"
# before it starts. This line was missing, which meant the documented
# Kubernetes path failed at its first command.
helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo update

helm dependency update infra/helm/prahari

# Name an image tag that exists. The chart defaults to its own release tag,
# and no release has been published yet, so without this file every pod stops
# at ImagePullBackOff. See "Container images" below.
TAG=sha-cbef435
{
  echo "services:"
  for service in api ingest enrichment alert-fusion agents actions connectors threatintel realtime web; do
    echo "  ${service}: {image: {tag: ${TAG}}}"
  done
  echo "ueba: {image: {tag: ${TAG}}}"
} > prahari-images.yaml

helm install prahari infra/helm/prahari \
  --namespace prahari --create-namespace \
  -f prahari-images.yaml \
  --set secrets.openai.apiKey=sk-... \
  --set postgresql.auth.password=changeme
```

## The `prahari-secrets` Secret the chart expects you to create

Every service reads `envFrom` a Secret named `prahari-secrets` that the chart
deliberately does **not** create — secret material belongs to the operator,
not to a values file that lands in a Helm release record. A chart install
sets `global.environment` to `production`, and in production the API
**refuses to boot on placeholder or missing secrets** (by design: the
alternative is a deployment that silently runs with a known `SECRET_KEY`).
Found live on a 2026-12-08 kind bring-up: the literal install above crashes
every Python service until this Secret exists.

```bash
kubectl -n prahari create secret generic prahari-secrets \
  --from-literal=DATABASE_URL='postgresql+asyncpg://prahari:<password>@<host>:5432/prahari?sslmode=require' \
  --from-literal=database-url='postgresql+asyncpg://prahari:<password>@<host>:5432/prahari' \
  --from-literal=REDIS_URL='redis://:<password>@<host>:6379/0' \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=JWT_SECRET="$(openssl rand -hex 32)" \
  --from-literal=PRAHARI_CREDENTIAL_KEY="$(python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
  --from-literal=METRICS_TOKEN="$(openssl rand -hex 24)" \
  --from-literal=REALTIME_INTERNAL_TOKEN="$(openssl rand -hex 24)" \
  --from-literal=PRAHARI_REALTIME_JWT_SECRET="$(openssl rand -hex 32)" \
  --from-literal=PRAHARI_SERVICE_TOKEN="$(openssl rand -hex 24)" \
  --from-literal=PRAHARI_THREATINTEL_SERVICE_TOKEN="$(openssl rand -hex 24)"
```

The sharp edges, each learned by hitting it:

- **`PRAHARI_CREDENTIAL_KEY` must be a Fernet key** (32 url-safe base64
  bytes, generated above with `cryptography`), not arbitrary hex — the
  connectors service refuses anything else at vault construction.
- **`database-url` (kebab-case) is a second, separate key**: the UEBA
  deployment maps it explicitly rather than inheriting `DATABASE_URL`, and
  UEBA's asyncpg path does not accept an `sslmode` query parameter — give
  it the bare URL and let the cluster's network policy carry the transport
  guarantee, or terminate TLS in front of Postgres.
- **`DATABASE_URL` must name an explicit `sslmode`** in production — the
  API refuses the libpq default (`prefer`), and refuses `disable` outright.
  `sslmode=require` is the floor; a test cluster whose Postgres has no TLS
  must run with `global.environment=development` (which is what the chart's
  own `ci/` overlays do) rather than weaken the production gate.
- **Kafka is not deployed by default** (`kafka.deploy.enabled=false`): the
  chart points every consumer at an external broker you provide. Set
  `kafka.deploy.enabled=true` to run the chart's own StatefulSet, and on a
  cleartext in-cluster broker set `PRAHARI_ALLOW_CLEARTEXT_KAFKA=1` in
  `prahari-secrets`, or the realtime service refuses to read security
  telemetry in the clear (its error names the variable).
- For a disposable test cluster, `infra/helm/prahari/ci/datastores.yaml`
  ships a single-pod Postgres and Redis with the two-role split the RLS
  policies require — explicitly not a production shape.

Every service lives under `services.<name>`. `--set api.image.tag=...`
addresses a path no template reads and silently changes nothing; the working
form is `--set services.api.image.tag=...`.

Override any of the defaults in [`infra/helm/prahari/values.yaml`](https://github.com/dramitsinghindia/Prahari/blob/main/infra/helm/prahari/values.yaml). For production deployments, walk through the [Hardening Runbook](https://github.com/dramitsinghindia/Prahari/blob/main/docs/runbooks/HARDENING.md) before exposing the platform on the public internet.

## Schema migrations and upgrades

A chart install sets `global.environment` to production, and the API only
applies migrations at boot when the environment is dev-class. So **`helm
upgrade` on its own does not migrate**: it rolls new code onto the previous
release's schema, every probe passes, and the first symptom is a request
failing on a column that does not exist.

Ask for the migration explicitly:

```bash
helm upgrade prahari infra/helm/prahari --namespace prahari \
  --reuse-values -f prahari-images.yaml --set runMigrations=true
```

That renders
[`templates/migrations-job.yaml`](https://github.com/dramitsinghindia/Prahari/blob/main/infra/helm/prahari/templates/migrations-job.yaml),
a `pre-install,pre-upgrade` hook at weight `-10` — ahead of anything else a
hook might do, because nothing should touch the new schema before it exists.
Four properties worth knowing:

- **Off by default.** `runMigrations: false`. A schema change is the one
  operation with no undo, so the flag is your consent — the same role
  `make upgrade` plays on the Compose side. Take a database backup first; the
  hook cannot roll a migration back.
- **Strict.** The Job sets `PRAHARI_MIGRATIONS_STRICT=1`. Without it the runner
  logs each failure and returns normally, so the Job exits 0, the hook passes,
  and the upgrade proceeds onto a partially-applied schema. It is set in the
  template rather than left to you, because the one thing this must never do is
  report success over a broken schema.
- **A hook, not an init container.** An init container runs once per pod: with
  `replicaCount: 2` that is two concurrent migration runs racing on every
  rollout, restart and reschedule — and it would migrate on a node drain. The
  hook runs once, before the Deployment is patched, and its failure aborts the
  upgrade with the old pods still serving the schema they match.
- **One source of connection detail.** The Job reads the same Secret and
  ConfigMap the API Deployment does, so it cannot end up migrating a different
  database from the one the application talks to.

The previous run's Job is deleted as the next one is created, so a failed
upgrade leaves its Job and its logs in the namespace:

```bash
kubectl -n prahari logs job/prahari-migrations
```

To migrate on your own schedule instead of at upgrade time, run the chain by
hand as the **owner** role:

```bash
kubectl -n prahari exec deploy/prahari-api -- python -m app.scripts.run_migrations
```

Either way, migrate before or during the rollout, never after. The full
procedure, the per-major breaking-change table and what upgrade testing does
and does not cover are in [Upgrades](../operations/upgrades.md); the
replica-level detail is in [HA deployment](../operations/ha-deployment.md).

## Container images

The images are on GHCR, for amd64 and arm64, and Cosign-signed. Anyone can pull
them without signing in. Two kinds of tag exist today:

| Tag | What it is |
| --- | --- |
| `sha-cbef435` | The build of one commit. It does not move, so use this kind on a cluster. |
| `latest` | The newest build. The chart pulls `IfNotPresent`, so a node keeps whichever `latest` it fetched first. |

**No release tag has been published yet.** An image with no `tag:` falls back
to the chart's `appVersion`, which names a release, so until one is published
every Prahari image needs a tag in your values. The file above covers every
default service. An optional component needs its own, for example
`--set honeytokens.image.tag=sha-cbef435` or
`--set optionalServices.slack-bot.image.tag=sha-cbef435`, and so do the
scheduled backup, `--set backup.image.tag=sha-cbef435`, and the other
components listed under [Scaling](#scaling).

Images are built by hand with the `Publish Images` workflow, not on every
merge. To use a newer build, take the newest `sha-` tag of `prahari-core-api`
from **Packages** on the repository's GitHub page, write `prahari-images.yaml`
again, and upgrade. The MCP server also needs its repository named:
`--set mcp.image.repository=ghcr.io/dramitsinghindia/prahari-mcp`.

The images keep their service's name, with two exceptions: the API is
`prahari-core-api`, and `alert-fusion` is `prahari-fusion`.

### The chart

**The chart is not in a registry yet**, so install it from a checkout as shown
above. `release.yml` packages and pushes it when a release is tagged, after
checking that its `appVersion` names images that exist.

`Chart.yaml` carries two versions. `appVersion` is the application, and is what
an unpinned `tag:` falls back to. `version` is the chart's own, and is what
`--version` will select once a chart is published.
`scripts/check_chart_version.py` refuses a release whose `appVersion` moved
while the chart version did not, and a chart edit with no version bump.

Verify a signature before deploying:

```bash
cosign verify \
  --certificate-identity-regexp '^https://github.com/dramitsinghindia/Prahari' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/dramitsinghindia/prahari-core-api:sha-cbef435
```

## Scaling

The chart deploys `api`, `ingest`, `enrichment`, `alert-fusion`, `agents`,
`actions`, `connectors`, `threatintel`, `web`, `realtime` and `ueba`.
`honeytokens`, `purpleTeam` and `mcp` are off by default, as are the four
`optionalServices`:

| Component | Enable with | Needs |
| --- | --- | --- |
| Slack bot | `--set optionalServices.slack-bot.enabled=true` | `SLACK_BOT_TOKEN`, `SLACK_SIGNING_SECRET`, the API and actions service tokens, `PRAHARI_INTERNAL_TOKEN` |
| Teams bot | `--set optionalServices.teams-bot.enabled=true` | `PRAHARI_TEAMS_CALLBACK_SECRET`, `TEAMS_APPROVALS_WEBHOOK_URL`, the two service tokens |
| Escalation bridge | `--set optionalServices.escalations.enabled=true` | `DATABASE_URL` (runtime role), `PRAHARI_ESCALATION_TEAMS_URL`. One replica, state on a 1 Gi volume, so a restart does not page every open case again |
| osquery TLS server | `--set optionalServices.osquery-tls.enabled=true` | `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `PRAHARI_OSQUERY_TLS_ENROLL_SECRET`, `SECRET_KEY`, `PRAHARI_SERVICE_TOKEN` |

Each reads its secrets from the release's `<release>-secrets` Secret, or per
variable through `optionalServices.<name>.secretEnv`. The addresses of the
API, actions and ingest are filled in from the release's own Services.

```bash
kubectl scale deployment prahari-agents --replicas=3 -n prahari
kubectl scale deployment prahari-api --replicas=2 -n prahari
```

Horizontal Pod Autoscaler manifests are included in the chart — enable them
with `--set services.api.autoscaling.enabled=true` (and similarly for
`agents`, `realtime`). As above, the `services.` prefix is load-bearing.

## Ingress

The chart ships an Ingress template. Configure your hostnames via values:

```yaml
ingress:
  enabled: true
  className: nginx
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
  hosts:
    - host: prahari.example.com         # web (Next.js, port 3000)
      paths: [ "/" ]
    - host: api.prahari.example.com     # api (FastAPI, port 8000)
      # /livez and /readyz, not /healthz — the API serves /health, /livez and
      # /readyz. /healthz belongs to realtime, mcp and osquery-tls, and 404s
      # here. Probe /readyz for readiness and /livez for liveness.
      paths: [ "/api", "/livez", "/readyz" ]
    - host: ws.prahari.example.com      # realtime (WebSocket + push, port 8002)
      paths: [ "/ws" ]
    - host: mcp.prahari.example.com     # MCP server (port 8003) — optional
      paths: [ "/mcp" ]
  tls:
    - secretName: prahari-tls
      hosts:
        - prahari.example.com
        - api.prahari.example.com
        - ws.prahari.example.com
        - mcp.prahari.example.com
```

## Network policies

The chart includes opinionated `NetworkPolicy` resources that restrict each service to only the dependencies it needs (for example, `agents` can reach Postgres, NATS, and OpenSearch but not the public internet). Enable them with `--set networkPolicies.enabled=true`. They are off by default to keep first-time installs frictionless, and on for any environment that holds real telemetry.
