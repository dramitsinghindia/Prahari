---
sidebar_position: 1
title: MCP server (Claude / Cursor / Cody)
description: Connect Prahari to Claude Desktop, Cursor, Cody, and Continue.dev via the Model Context Protocol.
---

# MCP server

The `@prahari/mcp` server is the official [Model Context Protocol](https://modelcontextprotocol.io) bridge between Prahari and modern AI assistants. Once installed, your assistant can list alerts, pull cases, run agent investigations, and **replay every step the agent took** — without leaving the chat or the IDE.

:::info Packaging status — ready, unpublished
The MCP server ships from [`services/mcp/`](https://github.com/dramitsinghindia/Prahari/tree/main/services/mcp) and works today from a source build. It is **not on npm**: `release.yml` builds and packs it on every tag, but the upload is blocked on registry credentials, which is an account action rather than a code change. `npx -y @prahari/mcp` does not resolve — use the source-build path below.
:::

MCP is the interface Claude Desktop, Cursor, Cody, Continue.dev and Zed use to reach external tools, so an analyst working in any of them can query Prahari without switching windows.

## Build from source

```bash
git clone https://github.com/dramitsinghindia/Prahari.git
cd Prahari/services/mcp
pnpm install
pnpm build               # writes services/mcp/dist/index.js
```

`dist/index.js` is an executable Node entry point. Every command below assumes you run it from the `services/mcp` directory.

## Supported hosts

| Host | Install command | Config file |
|---|---|---|
| **Claude Desktop** | `node dist/index.js install --host claude --prahari-url … --api-key …` | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| **Cursor** | `node dist/index.js install --host cursor --prahari-url … --api-key …` | `~/.cursor/mcp.json` |
| **Continue.dev** | `node dist/index.js install --host continue --prahari-url … --api-key …` | `~/.continue/config.json` |
| **Cody** | `node dist/index.js install --host cody --prahari-url … --api-key …` (prints a snippet) | VS Code User Settings → `cody.mcp.servers` |

Print the canonical config paths for your machine any time:

```bash
node dist/index.js install --list-paths
```

### Which launcher gets written

The installer has to decide how the host should start the server, and `--launcher` controls it:

| Value | Config entry | When it works |
|---|---|---|
| `auto` *(default)* | detects where this copy was resolved from and picks one of the two below | always correct |
| `node` | `node /abs/path/to/dist/index.js serve` | today, from a source build |
| `npx` | `npx -y @prahari/mcp serve` | only once the package is published |

From a clone, `auto` resolves to `node` with an absolute path. Forcing `--launcher npx` today writes an entry the host cannot start, and the installer warns on stderr when you do.

## 60-second quickstart

### 1. Mint an API key

In the Prahari console: **Settings → API Keys → New personal access token**. Give it `cases:read`, `alerts:read`, `detections:read`, and (if you want the agent to investigate from chat) `cases:investigate`. Copy the token — it's shown once.

### 2. Run the installer

```bash
node dist/index.js install --host claude \
  --prahari-url https://prahari.your-company.com \
  --api-key  prahari_pat_xxxxxxxxxxxx
```

The installer is **idempotent**. Re-running it with the same arguments is a no-op; re-running it with a new URL or key updates the entry in place.

### 3. Restart your assistant

- **Claude Desktop**: `Cmd+Q` then reopen.
- **Cursor**: open Settings → MCP and confirm the `prahari` server shows green.
- **Continue.dev**: `Cmd/Ctrl+Shift+P` → _Continue: Reload Window_.

### 4. Try it

Ask your assistant:

> _"Show me the open P0 cases in Prahari."_
>
> _"Replay the agent's reasoning on case INC-0421 step by step."_
>
> _"Why did the agent decide that 10.0.42.7 was malicious in run 7c1f…?"_

If the assistant asks for permission to call `prahari_*` tools, that's expected — every host requires explicit approval the first time.

## Tools exposed

The server advertises **24 tools** to your assistant. Discovery tools list things, deep-dive tools fetch one thing, the lake-query pair lets agents run governed SELECTs over the warm tier, and the replay tools expose the agent's own reasoning:

```mermaid
graph LR
  subgraph Discovery
    A1[prahari_list_alerts]
    A2[prahari_list_cases]
    A3[prahari_query_detections]
    A4[prahari_list_investigations]
    A5[prahari_lake_schema]
    A6[prahari_list_replay_reports]
    A7[prahari_list_actions]
  end
  subgraph Deep-dive
    B1[prahari_get_alert]
    B2[prahari_get_case]
    B3[prahari_get_detection_rule]
    B4[prahari_get_investigation]
    B5[prahari_get_triage_verdict]
    B6[prahari_get_replay_report]
  end
  subgraph Lake query
    D1[prahari_lake_query]
  end
  subgraph Action / replay
    C1[prahari_run_investigation]
    C4[prahari_preview_action]
    C2[prahari_replay_decision]
    C3[prahari_explain_step]
  end
  A2 --> B2 --> C1 --> C2 --> C3
  A5 --> D1
```

| Tool | What it does |
|---|---|
| `prahari_list_alerts` | Page through alerts with filters (severity, status, time range). |
| `prahari_get_alert` | Full alert detail including enrichments and matched detections. |
| `prahari_scale_report` | The dated scale report from committed performance runs; not an SLO. |
| `prahari_list_cases` | Page through cases with filters (status, owner, priority). |
| `prahari_get_case` | Full case detail including timeline and linked alerts. |
| `prahari_drill_targets` | Techniques a purple-team drill should exercise first, from this tenant's own evidence. |
| `prahari_case_shares` | Outside responders a case is shared with, and what each grant shows. |
| `prahari_query_detections` | Search detection rules by name, MITRE technique, or tag. |
| `prahari_get_detection_rule` | Inspect a single rule (logic, fixtures, FP notes). |
| `prahari_list_investigations` | Page through agent investigation runs. |
| `prahari_get_investigation` | Run summary (status, duration, agents involved, cost). |
| `prahari_get_triage_verdict` | What the agent decided about one alert: verdict, recommended actions, confidence with its rationale, and the analyst disposition. Says so explicitly when nothing has triaged the alert yet, because an absent verdict is not a benign one. |
| `prahari_list_replay_reports` | Replay evaluations: runs that graded Prahari triage against this tenant's own analysts' past decisions. |
| `prahari_get_replay_report` | One replay report, served as stored rather than re-rendered. A withheld headline stays withheld. |
| `prahari_list_actions` | Response actions this deployment can perform, and the vendor behind each. Listing one neither performs nor schedules it. |
| `prahari_lake_schema` | Discover allowlisted tables and column names in the warm tier — call this *before* `prahari_lake_query` so the agent doesn't guess column names. |
| `prahari_lake_query` | Run a read-only SELECT against the warm tier (lake). Per-tenant RLS, row caps, and the `lake:query` permission are enforced server-side. |
| **`prahari_run_investigation`** | Kick off the agent on a case and stream events back. The one tool here that is not read-only. |
| **`prahari_preview_action`** | Preview a response action: blast radius, reversibility, verification probe, approval tier. **Dry run only**, see below. |
| **`prahari_replay_decision`** | Walk the agent ledger step-by-step (recon, forensic, responder, reporter). |
| **`prahari_explain_step`** | Why-did-the-agent-do-this for a single step: prompt, response, tool I/O. |

`prahari_replay_decision` and `prahari_explain_step` read the investigation ledger, so the prompt, the response and the tool I/O behind any single agent step are retrievable from chat rather than only from the console.

### Annotations, and what is read-only

Every tool carries MCP behaviour annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`). A client that takes annotations seriously cannot tell "read-only" from "nobody said", and the safe reading of silence is "not read-only", so publishing them is what lets such a client decide for itself instead of making an operator vouch for each tool by name.

**Seventeen of the eighteen are read-only.** The exception is `prahari_run_investigation`, which starts an agent run: it writes ledger rows, spends model budget and can reach whatever the tenant has configured. It is annotated as such rather than quietly marked read-only, because that is the direction of dishonesty a client cannot detect. No tool is annotated destructive, because none is.

### Actions are previewed, never performed

`prahari_preview_action` is the only tool that touches the response surface, and it cannot perform an action. The path it requests is a module constant naming `/api/v1/live-actions/dry-run`; the sibling `/dispatch`, which performs an action against a live vendor, appears nowhere in the server's source, and a test asserts that by reading the source rather than by driving the handler, so a second action tool added later is caught too. The API route behind it forces `dry_run: true` server-side whatever the body says.

The boundary is deliberate. An MCP key is credential material that ends up in an editor's configuration file, and the distance between "preview" and "perform" should not be one careless string. Performing an action needs the Prahari console or API with an approval.

A preview returns the capability contract: blast radius, whether the action is reversible, the verification probe that would confirm it worked, and the approval tier it would need. That is what lets an assistant tell an analyst what containing a host would actually mean before anybody clicks anything.

## Configuration

All flags can be set via env vars; the CLI flag wins if both are present.

| Flag | Env var | Default | Notes |
|---|---|---|---|
| `--prahari-url` | `PRAHARI_URL` | `http://localhost:8081` | Base URL of the Prahari API. |
| `--api-key` | `PRAHARI_API_KEY` | _(none)_ | API key (`prahari_pat_…`) or JWT. Required for non-public endpoints. |
| `--timeout` | `PRAHARI_TIMEOUT_MS` | `20000` | Per-request timeout in ms. |
| `--verbose` | `PRAHARI_MCP_VERBOSE=1` | off | Lifecycle logs to stderr (stdout stays JSON-RPC clean). |

## Manual (no-installer) setup

If you'd rather edit JSON yourself, `install --dry-run` prints exactly what the installer would write:

```bash
node dist/index.js install --host claude --dry-run \
  --prahari-url https://prahari.your-company.com --api-key prahari_xxx
```

Paste the snippet under `mcpServers` in your host's config:

```json
{
  "mcpServers": {
    "prahari": {
      "command": "node",
      "args": ["/absolute/path/to/Prahari/services/mcp/dist/index.js", "serve"],
      "env": {
        "PRAHARI_URL": "https://prahari.your-company.com",
        "PRAHARI_API_KEY": "prahari_pat_xxxxxxxxxxxx"
      }
    }
  }
}
```

Once the package is published, the equivalent entry becomes `"command": "npx"` with `"args": ["-y", "@prahari/mcp", "serve"]` and no absolute path. Until then that form will not start.

## Verify before you fly

Before pointing your assistant at it, smoke-test the connection:

```bash
PRAHARI_URL=https://prahari.your-company.com \
PRAHARI_API_KEY=prahari_pat_xxx \
node dist/index.js doctor
```

`doctor` checks DNS, TLS, the Prahari `/health` endpoint, and that your API key is accepted. It exits non-zero on failure, so it's safe to wire into a pre-flight script.

## Security model

- **Your API key never leaves the machine** running the server. It's read from env or the host's local config file (mode `0600`) and used to sign requests to your Prahari instance.
- **Read-only by default** unless your API key has write scopes. `prahari_run_investigation` requires `cases:investigate`; everything else only needs `cases:read` / `alerts:read`.
- **Audit trail — read this before relying on it.** The API's `audit_middleware` records only mutating methods carrying a valid JWT, so the ten read tools (`prahari_list_*`, `prahari_get_*`, `prahari_lake_query`) produce **no server-side audit row**, and what it does record is an HTTP path rather than a tool name. Per-tool attribution comes instead from this server's own `mcp.tool_call` records: tool name, calling key's subject, argument *keys* (never values), latency, and outcome. Set `PRAHARI_MCP_TELEMETRY_URL` to a Prahari inbox token using the `ai-runtime` template to collect them; unset, nothing is emitted. `PRAHARI_MCP_AGENT_ID` names this server in the AI-estate inventory.
- **Outbound destinations** are your `PRAHARI_URL`, plus `PRAHARI_MCP_TELEMETRY_URL` when you configure one, plus the npm registry on `npx` cold-start if you launch that way.

## Troubleshooting

**The server doesn't appear in my assistant.** Restart the host fully (Claude Desktop: `Cmd+Q`, not just close the window). Then re-run `install --list-paths` and confirm the config file at the printed path actually contains a `prahari` entry under `mcpServers`.

**Tools fail with 401 / 403.** Re-mint the API key with the right scopes and re-run the installer; it will update the entry in place. Confirm with `node dist/index.js doctor`.

**Tools fail with "fetch failed" / timeouts.** Your assistant's host can't reach `PRAHARI_URL`. Check that the URL is reachable from the same machine (`curl $PRAHARI_URL/health`) and bump `--timeout 60000` if you're on a slow link.

**The config file is malformed.** The installer refuses to overwrite a config it can't parse, to avoid clobbering hand-edits. Fix or back up the file, then re-run.

## Registry listings

Directory sites index MCP servers from a descriptor committed next to the code rather than by scraping the repository. Prahari ships two:

| File | Read by | What it carries |
|---|---|---|
| [`services/mcp/server.json`](https://github.com/dramitsinghindia/Prahari/blob/main/services/mcp/server.json) | the [official MCP registry](https://registry.modelcontextprotocol.io) | Name (`io.github.dramitsinghindia/prahari`), description, version, repository and icon. |
| `glama.json` (repository root) | [Glama](https://glama.ai/mcp/servers) | The GitHub accounts permitted to maintain the listing. |

**Prahari is not listed in the MCP registry yet, and the reason is the npm packaging status above rather than a missing descriptor.** The registry stores metadata only — it never hosts the artifact — so a listing has to name a package a client can actually install. It also verifies that whoever publishes the listing owns that package: for npm it reads an `mcpName` field out of the published `package.json` and requires it to equal the server name. `services/mcp/package.json` already declares `"mcpName": "io.github.dramitsinghindia/prahari"`, so that check will pass the moment the package exists; what is missing is the package. Until then `server.json` deliberately declares no `packages` entry, because a listing pointing at an unresolvable package is worse for a reader than no listing.

Once `@prahari/mcp` is on npm, listing it is a short follow-up: add a `packages` entry naming the published version, then

```bash
brew install mcp-publisher          # or download the release binary
mcp-publisher login github
cd services/mcp && mcp-publisher publish
```

`mcp-publisher validate` checks `server.json` without publishing, and is worth running first.

Nothing in a registry listing changes how the server is installed by hand — the source build above keeps working, and an entry in a directory is discovery, not a new install path.

## Source & contributions

The package source lives in [`services/mcp`](https://github.com/dramitsinghindia/Prahari/tree/main/services/mcp). Tests, tool definitions, and the installer are all there. PRs welcome — the contract tests in [`tests/tools.test.ts`](https://github.com/dramitsinghindia/Prahari/blob/main/services/mcp/tests/tools.test.ts) will tell you immediately if you forget metadata, ordering, or naming conventions on a new tool.
