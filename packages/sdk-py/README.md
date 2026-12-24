# prahari-sdk

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-yellow.svg)](../../LICENSE)
[![PyPI release](https://img.shields.io/badge/pypi-not%20yet%20published-f59e0b)](https://github.com/dramitsinghindia/Prahari/blob/main/CHANGELOG.md)

Async Python client SDK for [Prahari](https://github.com/dramitsinghindia/Prahari).

> **Status — monorepo today, not yet on PyPI.** `pip install prahari-sdk` does not resolve; install from the monorepo source path below. The import path (`prahari_sdk`) and API surface stay identical once it ships.

## Installation

```bash
# Today (from this monorepo):
git clone https://github.com/dramitsinghindia/Prahari.git
cd Prahari && pip install -e packages/sdk-py

# Not yet on PyPI — the upload is blocked on registry credentials,
# which is an account action rather than a code change. Until then, install
# from source with the command above.
#   pip install prahari-sdk
```

## Quick start

```python
import asyncio
from prahari_sdk import PrahariClient


async def main():
    async with PrahariClient(
        base_url="https://your-prahari.example.com",
        token="prahari_...",
    ) as client:
        # List critical open alerts
        alerts = await client.alerts.list(severity="critical", status="open")
        print(f"Found {alerts.total} critical alerts")

        # Create a case
        case = await client.cases.create(
            title="Suspicious lateral movement",
            priority="high",
        )

        # Trigger a playbook
        run = await client.playbooks.run(
            "isolate-host",
            trigger_data={"host_id": "srv-prod-42", "case_id": case.id},
        )
        print("Playbook run:", run.run_id)


asyncio.run(main())
```

## GraphQL

```python
async with PrahariClient(base_url="...", token="...") as client:
    result = await client.graphql("""
        query {
            alerts(pageSize: 10, status: "open") {
                items { id title severity }
            }
        }
    """)
```

## API reference

All resource methods are `async` and return typed Pydantic models.

| Attribute | Methods |
|---|---|
| `client.alerts` | `list(filters?)`, `get(id)`, `update(id, **data)` |
| `client.cases` | `list(filters?)`, `get(id)`, `create(**data)`, `update(id, **data)`, `delete(id)` |
| `client.detections` | `list(page, page_size)`, `get(id)` |
| `client.connectors` | `list(page, page_size)`, `get(id)` |
| `client.playbooks` | `list(page, page_size)`, `get(id)`, `create(**data)`, `update(id, **data)`, `delete(id)`, `run(id, trigger_data?)`, `get_run(run_id)` |
| `client.api_keys` | `list()`, `create(req)`, `revoke(id)` |

## Development

```bash
pip install -e ".[dev]"
pytest
```
