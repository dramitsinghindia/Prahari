<div align="center">

<img src="apps/web/public/icons/icon-192.svg" alt="Prahari logo" width="96" height="96">

**A self-hosted AI Security Operations Center.** It ingests your security telemetry, detects and correlates threats, investigates them with AI agents whose reasoning is fully auditable, and proposes responses a human approves.

</div>

---

## What Prahari does

Telemetry arrives from your security tools. Prahari normalizes it, runs the 3368 executable rules of its 7409-rule library, groups what fires into incidents, investigates each one with an AI agent whose every prompt and tool call is recorded, and proposes an action. New threat intelligence re-sweeps the history you already collected, and a human approves before anything reaches a
vendor.

```
$ make smoke
[PASS] raw telemetry accepted by ingest
[PASS] event traversed the spine and became an alert
PASS: 10/10 stages
```

Sign in at the address `make up` printed. A tenant with nothing connected lands on a **setup wizard** rather than an all-zero
dashboard, and its state is read from your own data so it stays right if you connect a source through the API. The spec is
[`docs/openapi.yaml`](docs/openapi.yaml) — interactive docs are off in this production-class stack. Stuck? `make doctor`, which
on a host where you have not run `make up` yet says exactly that.

Press **Load sample data** in the wizard. Five scenarios take the same ingest path a real connector uses — not inserted rows — so watching them become alerts means watching the pipeline work. They span low to critical on purpose, because a first run where everything is a crisis teaches you nothing about how triage separates signal from routine. They are attributed to `Prahari` in the source column, refuse to load into a tenant that already has real alerts, and do **not** mark setup complete. ([what each step proves](https://dramitsinghindia.github.io/Prahari/docs/console/getting-started)) For the larger fixed corpus used by demos and evals, `make demo` loads a **synthetic** dataset — the pipeline shape, never a benchmark, a customer or an incident. Every row is `is_synthetic = true` and labelled in the console.

## Connect real data

Push, with a credential from `make ingest-token` (the tenant comes from it, not a header):

```bash
curl -X POST http://localhost:8081/v1/ingest/batch \
  -H 'Content-Type: application/json' -H "Authorization: Bearer $PRAHARI_INGEST_TOKEN" \
  -d '{"connector_id":"edr-1","connector_type":"crowdstrike","events":[{"severity":"high",
       "title":"Encoded PowerShell from Office","host":"WIN-FIN-01"}]}'
```

Or pull, by configuring one of **102 click-and-connect data connectors** in **Settings → Connectors** — Splunk, Sentinel,
Elastic, CrowdStrike, Okta, AWS and Kubernetes audit among those with vendor-specific normalization and setup docs
([coverage](https://dramitsinghindia.github.io/Prahari/docs/connectors/api-coverage)). Without a vendor profile a connector still ingests
through a generic mapping resolving host, user and source IP.

**A real cloud estate does not hand you its logs over a REST call.** Four collectors read the surfaces one
actually emits to: a CloudTrail organisation trail on **S3 notified over SQS** (management events, data events and VPC flow
logs), a **GCP Pub/Sub** subscription on a Cloud Logging sink, an **Azure Event Hubs** capture, and
a **syslog/CEF** listener that also reads [firewall logs](apps/docs/docs/connectors/firewalls.md). Each keeps a resumable cursor and a bounded per-poll budget, so a backlog applies backpressure.

**Vulnerability intelligence collects itself — no sources to configure.** A CVE names its advisory, patch note and often a
proof-of-concept repo; those references are the seed and the crawler walks outward, scoring each host by what it yields.
Extraction is deterministic code, never a model, because an exploit write-up is adversary-authored. Any public host, never
your own network; off by default ([how](https://dramitsinghindia.github.io/Prahari/docs/integrations/vulnerability-intelligence)).

Bringing existing detections? `packages/prahari-migrate` translates Splunk SPL, Sentinel KQL and Elastic EQL and **refuses
rather than approximating** what it cannot carry, because an almost-right rule is harder to find than a missing one: of the
2,005 Splunk rules bundled here 1,734 translate and 1,711 of those are partial ([what that means](apps/docs/docs/migration/from-splunk.md)).

## How it works

Ingest normalizes to a common shape and stamps an **activity projection** on every event — actor, action, resource, location, outcome, with `actor.kind` read from each vendor's own documented field rather than inferred — then Kafka carries it.
Then fusion runs 3368 executable detection rules, of 7409 on disk, plus 90 sliding-window rules (75 count across events; 15 match a staged chain — A then B then C by the same entity, in event-time order) and three more counters fusion declares in its own Python, applies **your tenant's own tuning** on top — the disables, floors and suppressions the console writes, so a rule you turned off actually stops firing — and decides what becomes an alert.
Correlation groups related alerts, an agent investigates and writes its reasoning to the Investigation Ledger, and a playbook may start from the result. Separately, new threat intelligence sweeps the lake for sightings you already collected, and a hypothesis becomes a hunt without anyone writing a query — the model fills a closed schema and every value is bound as a parameter, so it cannot express a query at all.

**A playbook triggered by an alert previews before it acts.** Three switches must agree — the
deployment, the tenant, the playbook — and every default is off; anything less runs in preview with its plan attached to the
alert. An approval step is a durable pause: the run suspends to Postgres, survives a restart, resumes after the approval, and
expires with a recorded outcome rather than hanging.

**Executable is earned, not declared.** A rule joins the compiled ruleset only after a vendor-shaped
event is replayed through the real connector and engine and that rule is *watched to fire* — never inferred from a directory or
an `enabled:` flag. The proof can fail: `--prove-gate` reverts the Windows connector and requires all 2,031 Windows rules to go
silent. It means reachable, not that it detects an attack. **Two** rules still cannot fire — down from 119, because a rule that
could not fire stopped being counted as executable — and both are waiting on a behavioural baseline. The ratchet only moves
down. ([why 961 were refused](docs/detections/sigma-compilation.md))

**Every answer carries its receipts.** The copilot cites each checkable claim to the ledger entry behind it and labels the rest *uncited*, and any investigation exports as a **signed evidence bundle** — byte-identical, prompts as digests, OCSF 1.9.0. ([how](docs/architecture/evidence-bundles.md))

**Beyond detection: the whole operating loop (new in v23.7).** Eight capability programs, each gated by tests with recorded negative controls: **your SIEM's own detection content managed from here** (versioned inventory, drift hashes, outcome-attributed rule health with honest denominators, governed tuning) · **a long-term archive tier** (open-format Parquet, rehydration, portability, scoped legal holds) · **phishing operations** (vendor alerts and user reports in one campaign model, strict three-outcome recipient scoping, BEC signals as evidence never verdicts) · **DLP and insider risk** (vendor-neutral findings, an expiring watchlist, governed share-revocation across four estates) · **AI-runtime security** (session sequences, runaway sessions, MCP drift, shadow AI) · **bounded hunting campaigns** (closed-schema plans; the model never writes query text) · **resolution over escalation** (owners, next-action clocks, policy-gated `resolved`) · **a co-managed operating model** (shift handoffs, a narrow-only responsibility matrix, escalation routing).
Completed actions **undo** through a governed mirror of forward dispatch, and investigation PDFs export from **persisted artifacts**, surviving restarts. Index: [docs/roadmap/capability-program.md](docs/roadmap/capability-program.md).

**Where state lives.** Twenty service trees (14 Python, 4 Go, 2 TypeScript) behind the Next.js console. Kafka is the
spine; Postgres holds the alerts, cases and the tamper-evident audit chain; Redis and Qdrant are in CORE too, and
`full` adds ClickHouse (the event lake), Neo4j (the entity graph) and OpenSearch (full-text search).

**[docs/architecture/README.md](docs/architecture/README.md)** walks that path one step at a time —
eleven steps, five diagrams, every box linking to the code — and [mirrors to the docs portal](https://dramitsinghindia.github.io/Prahari/docs/architecture).

## Deployment profiles

| Profile | Command | Services | RAM | What you get |
|---|---|---|---|---|
| **core** | `make up` | 16 | ~12 GB | The full alerting pipeline: ingest → detect → correlate → alert → triage → console, plus the LLM gateway, a local model, the CISA KEV threat feed, and the connector and response services the agent's vendor tools reach |
| **full** | `make up-full` | 22 | ~16 GB | Core plus event lake, entity graph, full-text search, enrichment |
| **demo** | `make up && make demo` | 16 | ~12 GB | Core plus labelled synthetic data |

CORE is the smallest deployment that takes a real event and produces a real alert, and **it needs no credentials to do either.**

**The model ships with the gateway.** Ollama runs a pinned Google Gemma 4 (`gemma4:e4b-it-q4_K_M`, 6.6 GB)
on the CPU, so `make up` produces real triage verdicts with real token counts in the Investigation Ledger —
not a stub. On a 72-alert synthetic benchmark it caught 34 of 36 attacks and raised no false alarm in 36 harmless alerts
([measurement and limits](apps/docs/docs/benchmark.md)). It dismissed the other 2, so keep a human on every closure. A
verdict takes about 25 seconds on 4 CPU cores, and the rail labels which path answered. Run it faster with
`make up-gpu`, `make up-host-llm`, or your own provider from the console ([all
four](apps/docs/docs/operations/where-the-model-runs.md)). **No hosted provider has ever been exercised here** — there is no
funded key, so per-model rows read *not measured* rather than zero. ([ADR-0006](docs/decisions/0006-llm-gateway-in-core.md))

**On an 8 GB host, use Qwen3 instead.** Put `PRAHARI_LLM_LOCAL_MODEL=qwen3:4b-instruct-2507-q4_K_M` in `.env` before
`make up`. CORE then fits in ~8 GB and `full` in ~12 GB. It caught 27 of the same 36 attacks.

**One real external feed ships on by default**: `services/threatintel` polls the public CISA Known Exploited
Vulnerabilities catalog — the one thing in a fresh install that is neither synthetic nor yours.

## Evaluation, reflex and replay

- **Every verdict scorecard names the model that actually served it** — gateway-attested, with an explicit provenance status; zero real calls or a deterministic fallback can never read as a model's performance.
- **Denominators are published, and the uncomfortable direction wins** — full-cohort recall keeps abstentions in the malicious denominator; alert reduction ships three labelled figures; unmeasured reads *not measured*, never `0`.
- **Replay is time-frozen; re-hunting is labelled** — evidence cutoffs enforced in the retrieval queries, the mutation boundary at the write adapter, and new-intel discoveries never counted as predictions at the original event time.
- **Model suitability is per task** — each configured model graded on locked evidence against a deterministic floor, with one-command reproduction against any local OpenAI-compatible endpoint.

## AI agents

Agents triage alerts and investigate incidents. What they can and cannot do:

- **They read** the alert, its correlated siblings, entity context, and prior verdicts for the same signature.
- **They call typed tools** — lake queries, graph traversals, enrichment lookups. The model picks the tool and passes arguments; it never writes SQL.
- **Everything is logged** to the Investigation Ledger — prompts, tool calls, citations, verdict, token cost — and exports as a signed bundle.
- **Grounding is checked.** A verdict citing an indicator the evidence never contained is demoted to human review rather than auto-closed.
- **A prompt is validated before it is sent.** Raw logs, OCSF payloads and secret-shaped values are refused, not redacted after the fact.
- **No vendor is touched without a human**, unless a tenant has explicitly granted autonomy for that verb. Every response step is graded against its own capability contract at dispatch, so approving a playbook never authorises whatever its steps happen to contain, and an approver must hold the required permission tier and must not be the person who requested the action.

## Project maturity

**Stable is defined, and a gate enforces it.** It was ungated prose until three rows were found describing coverage that did not exist. A row is Stable only with a check that runs on every pull request with no path filter, drives the real production path against real infrastructure, and has a **negative control proven by breaking the thing and watching it go red**. ([the bar](docs/audit/MATURITY_DEFINITION.md))

| Capability | Status | Tested | Production ready |
|---|---|---|---|
| Ingest → detect → correlate → alert | Stable | E2E + unit | Yes |
| Detection engine (3368 executable rules) of 7409 | Stable | Replay proof | Yes |
| Alert correlation into incidents | Stable | Unit | Yes |
| REST API + web console | Stable | Unit + integration | Yes |
| AI triage + Investigation Ledger | Stable | Live Postgres ledger + a PR-gated local-model agent run. No hosted provider has been exercised | Yes, copilot mode |
| Event lake + hunting (ClickHouse) | Stable | Live ClickHouse on the shipped DDL, with a negative control | Yes, `full` profile |
| Retro-hunts when new intel arrives | Stable | Live ClickHouse + Kafka with the flag on, with a negative control | Opt-in, `full` profile |
| 68-hunt YAML library, compiled against tenant events in the lake | Stable | Live ClickHouse: scheduled hunts read tenant data and refuse to fall back to the fixture; all 114 field names the corpus filters on compile, via a lake column or the stored payload | Yes, `full` profile |
| SCIM 2.0 provisioning | Stable | Live Postgres through the real app: PATCH in both providers' dialects, group membership, deprovisioning proved by its consequences, with a negative control | Yes |
| White-label branding | Stable | Live Postgres: the scheduled report and its covering email carry the organisation's brand, with two negative controls | Yes |
| Usage metering | Stable | Live ClickHouse on the shipped DDL, with a negative control that makes an unscoped meter fail | Yes |
| Entity graph (Neo4j) | Stable | Live Neo4j against the production reader, with a negative control | Yes, `full` profile |
| Governed response actions | Stable | Live socket: permits, refuses, never leaks a refusal, with a negative control | Human-approved only |
| Alert-triggered playbooks, with a durable approval pause | Stable | Live Postgres: suspend, restart, resume, expiry, with a negative control | Yes — three opt-ins deep, preview by default |
| Per-tenant detection tuning in the live engine | Stable | Live Postgres: tuning written changes what the engine fires, with a negative control | Yes |
| Scheduled connectors | Stable | Live scheduler polls a stub vendor into ingest, with a negative control | Yes |
| UEBA | Stable | Live Postgres: migrations, scoring, persistence, isolation, with a negative control | Yes, `full` profile |
| Package and image distribution (npm, PyPI, GHCR) | Beta | Ready, unpublished. Nothing is on a registry under the Prahari name yet, so there is no registry state to verify | Install from a checkout: `pip install -e packages/prahari-sandbox`. Compose builds the images locally on first run |

## What Prahari is not

- **Not a drop-in SIEM replacement.** It correlates and investigates. The event lake holds up to 400 days hot, and an opt-in archive tier exports closed months to your own S3-compatible bucket as signed, verified Parquet — rehydratable for investigation, exportable for portability (readable with any Parquet reader; the gate proves it with DuckDB). Compliance search over decades of archives remains SIEM territory.
- **Not able to see telemetry you have not connected.** There is no discovery.
- **Not autonomous by default.** Response requires explicit policy authorization and a human approver.
- **Demo and sample incidents are not real incidents**, and benchmark numbers are substrate self-consistency measures, not live agent accuracy — labelled as such wherever published.

## Troubleshooting

`make doctor` checks host tools, memory, disk, every port and each datastore by *querying* it rather than asking whether its container is up, then prints the command to run next. A container killed by a full Docker VM is named as that, not as the service that happened to die.

## Security

Secrets are generated per deployment and never committed; connector credentials are encrypted at rest. Services connect to Postgres as a DML-only role, so row-level security actually applies, and tenant isolation is enforced at the query layer in every store. RBAC gates every mutating route, ingest is authenticated, and the default install sends no prompt anywhere — the model runs beside it.

SAML and OIDC sign-in with per-connection tenant and group mapping, SCIM provisioning, and console
**MFA** — TOTP with recovery codes, enforceable per tenant. Attribute conditions, time-boxed
elevation and workload identities run inside the one permission path, where a condition can only narrow a permission and never
grant one. ([SSO](apps/docs/docs/operations/enterprise-sso.md) · [access governance](docs/security/access-governance.md))

**A service with no credential refuses to serve rather than serving unauthenticated.** The [changelog](CHANGELOG.md) records each fix; report via [SECURITY.md](SECURITY.md).

## Developing

```bash
make test        # unit tests for every service
make smoke       # the golden pipeline, against a running stack
make stats       # recount every figure this README publishes
```

