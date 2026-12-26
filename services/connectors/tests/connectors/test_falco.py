"""Tests for the Falco connector (T4.2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.connectors import CONNECTOR_REGISTRY
from app.connectors.base import Capability
from app.connectors.falco import FalcoConnector

_FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "falco" / "sample_event.json"


@pytest.fixture(scope="module")
def fixture() -> list[dict]:
    return json.loads(_FIXTURE.read_text())


def test_schema_valid():
    schema = FalcoConnector.schema()
    assert schema.connector_id == "falco"
    assert schema.category == "siem"
    assert schema.fields == []
    assert Capability.PULL_ALERTS in FalcoConnector.capabilities()


def test_registry_contains_falco():
    assert "falco" in CONNECTOR_REGISTRY
    assert CONNECTOR_REGISTRY["falco"] is FalcoConnector


def test_normalize_critical_preserves_critical(fixture):
    out = FalcoConnector().normalize(fixture[0])
    assert out["source"] == "falco"
    assert out["severity"] == "critical"
    assert out["raw_event"]["priority"] == "CRITICAL"
    assert out["actor"] == "root"
    assert out["namespace"] == "prod"
    assert out["event_type"] == "falco.terminal_shell_in_container"


def test_normalize_error_to_medium(fixture):
    out = FalcoConnector().normalize(fixture[1])
    assert out["severity"] == "medium"
    assert out["event_type"] == "falco.write_below_etc"


def test_normalize_informational_to_info(fixture):
    out = FalcoConnector().normalize(fixture[2])
    assert out["severity"] == "info"


def test_normalize_emergency_alert_warning():
    c = FalcoConnector()
    # Syslog ordering: EMERGENCY and ALERT outrank CRITICAL, so none of
    # them may rank below it.
    assert c.normalize({"priority": "EMERGENCY", "rule": "x"})["severity"] == "critical"
    assert c.normalize({"priority": "ALERT", "rule": "x"})["severity"] == "critical"
    assert c.normalize({"priority": "WARNING", "rule": "x"})["severity"] == "low"
    assert c.normalize({"priority": "NOTICE", "rule": "x"})["severity"] == "info"


@pytest.mark.asyncio
async def test_it_says_where_falco_must_be_pointed():
    # Settings saved by the version that claimed to run a webhook still load.
    connector = FalcoConnector(webhook_path="/v1/webhooks/falco", shared_secret="x")  # noqa: S106 - test
    result = await connector.test_connection()
    assert result["success"] is False
    assert "Falco template" in result["error"]
    assert await connector.fetch_alerts() == []
