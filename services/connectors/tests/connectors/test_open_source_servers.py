"""Keycloak, CrowdSec and OpenSearch, over HTTP, against replies their servers gave."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from app.connectors import crowdsec, keycloak
from app.connectors.crowdsec import CrowdSecConnector
from app.connectors.keycloak import KeycloakConnector
from app.connectors.opensearch import OpenSearchConnector

_FIXTURES = Path(__file__).parents[1] / "fixtures"
#: Long enough for a recorded reply to stay inside the window.
_EVER = 60 * 60 * 24 * 365 * 50


def _fixture(name: str) -> Any:
    return json.loads((_FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _signed_out() -> Iterator[None]:
    crowdsec._tokens.clear()
    keycloak._without_scope.clear()
    yield


def _keycloak(router: respx.MockRouter, *, knows_scope: bool = True, takes_time: bool = True) -> list[httpx.Request]:
    data, tokens = _fixture("keycloak"), []

    def token(request: httpx.Request) -> httpx.Response:
        tokens.append(request)
        if b"kc-admin-api" in request.content and not knows_scope:
            return httpx.Response(400, json={"error": "invalid_scope"})
        return httpx.Response(200, json={"access_token": "t"})

    def page(rows: list[dict]) -> Any:
        def reply(request: httpx.Request) -> httpx.Response:
            if request.url.params["dateFrom"].isdigit() and not takes_time:
                return httpx.Response(400, text="expected format is yyyy-MM-dd")
            return httpx.Response(200, json=rows)

        return reply

    router.post("/realms/corp/protocol/openid-connect/token").mock(side_effect=token)
    router.get("/admin/realms/corp/events").mock(side_effect=page(data["events"]))
    router.get("/admin/realms/corp/admin-events").mock(side_effect=page(data["admin_events"]))
    return tokens


@pytest.mark.asyncio
@pytest.mark.parametrize("current", [True, False], ids=["26.8", "22.0"])
async def test_keycloak_events_and_admin_events(current: bool) -> None:
    with respx.mock(base_url="https://sso.test") as router:
        tokens = _keycloak(router, knows_scope=current, takes_time=current)
        connector = KeycloakConnector("https://sso.test/", "corp", "prahari", "s")
        events = await connector.fetch_alerts(_EVER)
        assert len(tokens) == (1 if current else 2)
        await connector.fetch_alerts(_EVER)
        assert len(tokens) == (2 if current else 3), "an older server was asked for the scope twice"

    failed = next(e for e in events if e["outcome"] == "failure")
    # The names the brute-force rule counts.
    assert (failed["event_type"], failed["user"], failed["severity"]) == ("authentication", "asha", "medium")
    assert failed["src_ip"]
    lockout = next(e for e in events if "lockout" in e["title"])
    assert (lockout["severity"], lockout["username"]) == ("high", "asha")
    assert not [e for e in events if e.get("application") == "prahari"], "its own sign-in came back as an event"
    assert any(e["event_type"] == "keycloak.admin.create" and e["severity"] == "low" for e in events)


def test_keycloak_granting_an_administrator_role_is_high() -> None:
    raw = next(e for e in _fixture("keycloak")["admin_events"] if e["resourceType"] == "CLIENT_ROLE_MAPPING")
    connector = KeycloakConnector("https://sso.test", "corp", "prahari", "s")
    assert connector.normalize(raw)["severity"] == "low"  # view-events
    raised = connector.normalize({**raw, "representation": json.dumps([{"name": "realm-admin"}])})
    assert (raised["severity"], raised["title"]) == ("high", "Keycloak: administrator role granted")
    assert connector.normalize({**raw, "representation": '[{"name": "realm-ad'})["severity"] == "low"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("config", "success", "says"),
    [
        (httpx.Response(200, json={"eventsEnabled": True, "adminEventsEnabled": True}), True, ""),
        (httpx.Response(200, json={"eventsEnabled": False}), False, "does not save events"),
        (httpx.Response(401), False, "kc-admin-api"),
        (httpx.Response(403), False, "view-events"),
    ],
)
async def test_keycloak_connection_test_says_what_to_change(config: httpx.Response, success: bool, says: str) -> None:
    with respx.mock(base_url="https://sso.test", assert_all_called=False) as router:
        _keycloak(router)
        router.get("/admin/realms/corp/events/config").mock(return_value=config)
        result = await KeycloakConnector("https://sso.test", "corp", "prahari", "s").test_connection()
    assert result["success"] is success
    assert says in str(result.get("error", ""))


@pytest.mark.asyncio
async def test_crowdsec_reports_the_attack_and_not_the_manual_ban() -> None:
    with respx.mock(base_url="http://cs.test") as router:
        login = router.post("/v1/watchers/login").respond(json={"token": "t", "expire": "2099-01-01T00:00:00Z"})
        router.get("/v1/alerts").respond(json=_fixture("crowdsec"))
        connector = CrowdSecConnector("http://cs.test", "prahari", "s")
        [event] = await connector.fetch_alerts(_EVER)
        await connector.fetch_alerts(_EVER)
    assert login.call_count == 1
    assert event["title"] == "CrowdSec: ssh-bf from 203.0.113.9"
    assert (event["src_ip"], event["hostname"], event["username"]) == ("203.0.113.9", "web1", "root")
    assert event["mitre_techniques"] == ["T1110"]
    assert event["severity"] == "low"  # already banned
    raw = event["raw_event"]
    assert connector.normalize({**raw, "decisions": None})["severity"] == "medium"
    assert connector.normalize({**raw, "decisions": None, "scenario": "crowdsecurity/CVE-2021-44228"})["severity"] == "high"


@pytest.mark.asyncio
async def test_opensearch_alert_carries_the_rule_and_the_record_that_matched() -> None:
    data = _fixture("opensearch")
    monitor = {
        "id": "m1",
        "monitor_name": "Logins",
        "trigger_name": "Too many",
        "state": "ACTIVE",
        "severity": "2",
        "start_time": 1798287565361,
    }
    broken = {**monitor, "id": "m2", "state": "ERROR"}
    with respx.mock(base_url="https://os.test") as router:
        router.post("/_plugins/_security_analytics/detectors/_search").respond(
            json={"hits": {"hits": [{"_id": "d1", "_source": {"name": "windows"}}]}}
        )
        router.get("/_plugins/_security_analytics/alerts").respond(json={"alerts": data["alerts"]})
        router.get("/_plugins/_security_analytics/findings/_search").respond(json={"findings": data["findings"]})
        router.get("/_plugins/_alerting/monitors/alerts").respond(json={"alerts": [monitor, broken]})
        events = await OpenSearchConnector("https://os.test", "u", "p").fetch_alerts(_EVER)
    assert {e["title"] for e in events} == {"Encoded PowerShell two", "Too many"}
    detected = next(e for e in events if e["title"] == "Encoded PowerShell two")
    assert (detected["hostname"], detected["username"], detected["src_ip"]) == ("pc1", "asha", "203.0.113.9")
    assert detected["mitre_techniques"] == ["T1059.001"]
    assert detected["severity"] == "critical"
    assert next(e for e in events if e["title"] == "Too many")["severity"] == "high"


@pytest.mark.asyncio
async def test_opensearch_without_security_analytics_still_reads_monitors() -> None:
    missing = httpx.Response(400, text='{"error":"no handler found for uri"}')
    with respx.mock(base_url="https://os.test", assert_all_called=False) as router:
        router.post("/_plugins/_security_analytics/detectors/_search").mock(return_value=missing)
        alerts = router.get("/_plugins/_alerting/monitors/alerts").respond(json={"alerts": []})
        connector = OpenSearchConnector("https://os.test", "u", "p")
        assert (await connector.test_connection())["success"] is True
        assert await connector.fetch_alerts(300) == []
        alerts.mock(return_value=missing)
        assert "plugin" in (await connector.test_connection())["error"]
