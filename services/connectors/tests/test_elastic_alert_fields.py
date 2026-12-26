"""An Elastic Security alert keeps who, what and where, through the real poll."""

from __future__ import annotations

import httpx
import pytest
import respx
from app.connectors.elastic import ElasticConnector

ALERT = {
    "@timestamp": "2026-12-26T10:00:00Z",
    "kibana.alert.uuid": "e1",
    "kibana.alert.rule.name": "Credential dumping",
    "kibana.alert.severity": "critical",
    "host.name": "pc1",
    "user.name": "asha",
    "source.ip": ["203.0.113.9", "203.0.113.10"],
    "destination.ip": "10.0.0.5",
    "process.name": "dump.exe",
    "process.command_line": "dump.exe --all",
    "process.hash.sha256": "a" * 64,
}


@pytest.mark.asyncio
@respx.mock
async def test_the_alert_keeps_its_addresses_process_and_hash():
    route = respx.post("https://es/_query").mock(
        return_value=httpx.Response(200, json={"columns": [{"name": k} for k in ALERT], "values": [list(ALERT.values())]})
    )
    [event] = await ElasticConnector(base_url="https://es", api_key="k").fetch_alerts(300)
    assert event["src_ip"] == "203.0.113.9"
    assert event["dst_ip"] == "10.0.0.5"
    assert event["process_name"] == "dump.exe"
    assert event["command_line"] == "dump.exe --all"
    assert event["sha256"] == "a" * 64
    # Oldest first, so a burst over the limit loses the newest, which the next poll reads.
    assert b"SORT @timestamp ASC" in route.calls[0].request.content
