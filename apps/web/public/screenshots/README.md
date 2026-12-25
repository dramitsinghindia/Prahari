# `apps/web/public/screenshots/`: real console captures

Every image here is a screenshot of a running Prahari deployment. None is a
mockup, a design comp, or a demo-mode capture.

**Nothing here was taken with `make demo`.** A screenshot of the synthetic demo
dataset presented as the product working on real data would break a standing rule
of this repository. If a capture is ever taken from demo mode, the table below
and every caption that uses it must say so.

## How these were produced

All twenty were taken together on **2026-12-25** from this tree, whose version
reads `v24.5.0`, by
[`apps/web/e2e/screenshots/capture-docs.mjs`](../../e2e/screenshots/capture-docs.mjs):
Chromium at 1440x900, signed in through the real login form, demo mode off.

What is real in them:

- **The pipeline.** Ingest, Kafka, fusion, the API, triage, realtime, the graph
  writer and threat intelligence all ran on one host, from this tree, as separate
  processes rather than from the published container images. Every alert was
  normalized, detected, promoted and stored by those services. No alert was
  inserted into the database.
- **The threat intelligence.** CISA Known Exploited Vulnerabilities entries,
  fetched live from the public catalogue: 1,867 at capture. Not ours, unmodified.
- **The AI verdicts.** Produced by `qwen3:4b-instruct-2507-q4_K_M` on the same
  machine, one for each of the eleven alerts. No hosted provider was configured.
- **The empty states.** No connector and no SIEM was configured, and the event
  lake was not running, so the pages that need them are genuinely empty.

What was **authored**:

- **The security events.** Twelve test events, written for this purpose in the
  formats of the vendors they name and pushed through the ingest API. No product
  of those vendors was connected. Eleven became alerts. They describe no real
  intrusion and no caption may imply they do.
- **The three cases**, created through the API over those alerts, with titles
  written for the purpose.

A verdict in these images is what the model said, not an endorsement. It judged
the *Volume shadow copies deleted* event `benign`, which an analyst should
question.

## The captures

| File | Surface | What it shows |
|---|---|---|
| `dashboard.png` | `/dashboard` | Eleven active alerts, the most severe first. `MTTR` reads *not measured* because no case was closed. |
| `soc-operations.png` | `/dashboards/operations` | System Health: eleven events, eleven alerts, no connector configured, nothing rejected. |
| `alerts-queue.png` | `/alerts?view=alerts` | The eleven alerts with the Investigation Rail open beside them. |
| `investigation-rail.png` | `/alerts` → row → Story | One stage observed, and the rail says nothing was inferred about what came before or after. |
| `ai-triage-verdict.png` | `/alerts` → row → Details | The local model's verdict, `true positive` at 95/100, with its own words. Groundedness reads *not assessed*. |
| `entity-risk-queue.png` | `/alerts` | The users, hosts and addresses those alerts touched, scored by fusion, with the hosts each was seen on. |
| `cases.png` | `/cases` | The three cases, none assigned. |
| `case-related-cases.png` | `/cases/{id}` | A case and the other case that shares an alert with it. |
| `threat-intel-kev.png` | `/threat-intel` | 1,867 indicators in the store and 100 on the page, counted separately. |
| `attack-graph.png` | `/graph` | The graph with Neo4j running. The only relationship these events produced is a user triggering a detection. |
| `attack-graph-core-degraded.png` | `/graph` | The same page with Neo4j stopped, as in the core profile. It says what is missing instead of drawing a graph. |
| `hunt.png` | `/hunt` | The hunt editor with its opening example. No hunt was run. The editor component was served from a local copy of the same published version its CDN serves, because the capture host could not reach that CDN. |
| `federated-search.png` | `/federated-search` | No SIEM connected, and which ones it would query. |
| `detection-rules.png` | `/detection` | The rules the engine loaded, and `0 authored here`. A loaded rule is not the same measurement as the executable-rule count the documentation quotes. |
| `playbooks.png` | `/playbooks` | The 66 playbooks an install starts with. |
| `playbook-editor.png` | `/playbooks/{id}` | A shipped nine-step playbook, as a list and as the graph that runs. Step 6 waits for a person. |
| `connector-wizard.png` | `/connectors` | Nothing connected: the counters read zero. |
| `onboarding-model.png` | `/onboarding` | The setup guide. It reports no bundled model at its default address, because this deployment served its model elsewhere. |
| `byok-bedrock.png` | `/settings?tab=deployment` | The provider form on AWS Bedrock. No credential was entered and no provider was contacted. |
| `byok-vertex.png` | `/settings?tab=deployment` | The same form on Google Vertex AI, likewise. |

The documentation site embeds seven images from `apps/docs/static/img/console/`: copies
of `dashboard`, `soc-operations`, `alerts-queue`, `ai-triage-verdict` and
`threat-intel-kev`, and two of its own, `notifications-settings` and
`responder-notifications` (the phone app, at an iPhone 14's size).

## Refreshing them

```bash
PRAHARI_SCREENCAST_URL=http://localhost:3000 \
PRAHARI_SCREENCAST_EMAIL=you@example.com PRAHARI_SCREENCAST_PASSWORD=... \
  node apps/web/e2e/screenshots/capture-docs.mjs
```

Name captures to take only those. `attack-graph-core-degraded` is taken only by
name, with Neo4j stopped. **Your own system holds your own data**: look at every
image before you publish it.

`.github/workflows/console-visuals.yml`, started by hand, refreshes four of them
(`alerts-queue`, `soc-operations`, `ai-triage-verdict`, `threat-intel-kev`) from
the **seeded demo stack** and opens a pull request. Merging one means rewriting
the rows above to say so.

Then, in the same commit:

1. **Read the captions again.** An image and the sentence under it are one claim.
   They are used in `apps/docs/docs/architecture.md`,
   `apps/docs/docs/console/navigation.md`, the technical guide under
   `apps/web/content/papers/`, and the landing page's `ProductTour.tsx` and
   `Hero.tsx`.
2. **Run `make papers`.** The PDFs embed these files, and
   `scripts/render_white_paper.py --check` fails until they are rendered again.
