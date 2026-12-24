# @prahari/sdk

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-yellow.svg)](../../LICENSE)
[![npm release](https://img.shields.io/badge/npm-not%20yet%20published-f59e0b)](https://github.com/dramitsinghindia/Prahari/blob/main/CHANGELOG.md)

TypeScript client SDK for [Prahari](https://github.com/dramitsinghindia/Prahari) — auto-generated types from `docs/openapi.yaml`, hand-crafted ergonomic API.

> **Status — monorepo today, not yet on npm.** `npm install @prahari/sdk` does not resolve; use the monorepo source path below. The import path (`@prahari/sdk`) and API surface stay identical once it ships.

## Installation

```bash
# Today (from this monorepo):
git clone https://github.com/dramitsinghindia/Prahari.git
cd Prahari && pnpm --filter @prahari/sdk install

# Not yet on npm — the upload is blocked on registry credentials,
# which is an account action rather than a code change. Until then, install
# from source with the command above.
#   npm install @prahari/sdk
#   pnpm add @prahari/sdk
```

## Quick start

```ts
import { PrahariClient } from "@prahari/sdk";

const client = new PrahariClient({
  baseUrl: "https://your-prahari.example.com",
  token: process.env.PRAHARI_API_TOKEN!, // JWT or prahari_… API key
});

// List critical open alerts
const alerts = await client.alerts.list({
  severity: "critical",
  status: "open",
  pageSize: 50,
});
console.log(`Found ${alerts.total} critical alerts`);

// Create a case
const newCase = await client.cases.create({
  title: "Suspicious lateral movement",
  priority: "high",
});

// Trigger a playbook
const run = await client.playbooks.run("isolate-host", {
  hostId: "srv-prod-42",
  caseId: newCase.id,
});
console.log("Playbook run:", run.runId);
```

## GraphQL

```ts
const result = await client.graphql<{ alerts: { items: unknown[] } }>(`
  query {
    alerts(pageSize: 10, status: "open") {
      items { id title severity }
    }
  }
`);
```

## API reference

All resource sub-clients live on the `PrahariClient` instance:

| Namespace | Methods |
|---|---|
| `client.alerts` | `list(filters?)`, `get(id)`, `update(id, data)` |
| `client.cases` | `list(filters?)`, `get(id)`, `create(data)`, `update(id, data)`, `delete(id)` |
| `client.detections` | `list(params?)`, `get(id)` |
| `client.connectors` | `list(params?)`, `get(id)` |
| `client.playbooks` | `list(params?)`, `get(id)`, `create(data)`, `update(id, data)`, `delete(id)`, `run(id, triggerData?)`, `getRun(runId)` |
| `client.apiKeys` | `list()`, `create(data)`, `revoke(id)` |

## Development

```bash
# Regenerate types from the OpenAPI schema
pnpm codegen

# Build
pnpm build

# Run tests
pnpm test
```
