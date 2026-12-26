"""DefSIEM connector, over HTTP, against an alert a DefSIEM server returned."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from app.connectors import defsiem
from app.connectors.defsiem import DefSIEMConnector

URL = "https://siem.test:8443"
ALERT = json.loads((Path(__file__).parents[1] / "fixtures" / "defsiem_alert.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _signed_out() -> Iterator[None]:
    defsiem._tokens.clear()
    yield
    defsiem._tokens.clear()


def _connector(**kwargs: object) -> DefSIEMConnector:
    return DefSIEMConnector(URL, "reader", "secret", **kwargs)  # type: ignore[arg-type]


def _row(alert_id: str, seconds_ago: float = 10) -> dict:
    stamp = datetime.now(UTC) - timedelta(seconds=seconds_ago)
    return {
        "id": alert_id,
        "ts": stamp.strftime("%Y-%m-%dT%H:%M:%S.000+0000"),
        "rule_id": "DS-AUTH-1002",
        "rule_name": "SSH brute force",
        "severity": "high",
        "host": "db1",
        "source_ip": "203.0.113.9",
        "user_name": "root",
        "summary": "SSH brute force from 203.0.113.9",
    }


def _login(router: respx.MockRouter) -> respx.Route:
    return router.post("/api/v1/auth/login").mock(return_value=httpx.Response(200, json={"token": "t", "expires_in": 28800}))


def _detail(router: respx.MockRouter, module: str = "sshd") -> respx.Route:
    def reply(request: httpx.Request) -> httpx.Response:
        body = {**ALERT, "id": request.url.path.rsplit("/", 1)[1], "timestamp": "2026-12-26T09:00:00.000+0000"}
        body["data"] = {**ALERT["data"], "event": {**ALERT["data"]["event"], "module": module}}
        return httpx.Response(200, json=body)

    return router.get(path__regex=r"^/api/v1/alerts/[^/]+$").mock(side_effect=reply)


def test_normalize_a_real_alert() -> None:
    event = _connector().normalize(ALERT)
    assert event["severity"] == "critical", "the vendor's top tier stays the top tier"
    assert event["title"] == "Recovery inhibition on win-lab: bcdedit /set {default} recoveryenabled no"
    assert (event["hostname"], event["username"], event["process_name"]) == ("win-lab", "analyst", "bcdedit.exe")
    assert event["command_line"] == "bcdedit /set {default} recoveryenabled no"
    assert event["sha256"] == "1" * 64
    assert event["mitre_techniques"] == ["T1490"]
    assert event["external_id"] == ALERT["id"]
    # When it happened, with an offset ingest can read.
    assert event["timestamp"] == "2026-12-26T08:31:24.986000+00:00"
    assert event["raw_event"] is ALERT


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_poll_signs_in_once_and_reads_each_alert(respx_mock: respx.MockRouter) -> None:
    login, detail = _login(respx_mock), _detail(respx_mock)
    listing = respx_mock.get("/api/v1/alerts").mock(return_value=httpx.Response(200, json={"items": [_row("a"), _row("b", 20)]}))
    first = await _connector().fetch_alerts(300)
    await _connector().fetch_alerts(300)

    assert {e["external_id"] for e in first} == {"a", "b"}
    assert detail.call_count == 4
    assert login.call_count == 1, "every sign-in is a line in DefSIEM's audit log"
    assert listing.calls[0].request.url.params["severity"] == "medium,high,critical"
    assert listing.calls[0].request.headers["authorization"] == "Bearer t"


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_an_expired_token_is_replaced(respx_mock: respx.MockRouter) -> None:
    login = _login(respx_mock)
    respx_mock.get("/api/v1/alerts").mock(side_effect=[httpx.Response(401), httpx.Response(200, json={"items": []})])
    assert await _connector().fetch_alerts(300) == []
    assert login.call_count == 2


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_pages_are_read_until_the_window_starts(respx_mock: respx.MockRouter, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(defsiem, "_PAGE", 2)
    _login(respx_mock)
    _detail(respx_mock)
    pages = {
        "0": [_row("a"), _row("b")],
        "2": [_row("b"), _row("c")],  # one alert arrived meanwhile, so b is seen again
        "4": [_row("d"), _row("too-old", 4000)],
    }
    listing = respx_mock.get("/api/v1/alerts").mock(
        side_effect=lambda request: httpx.Response(200, json={"items": pages[request.url.params["offset"]]})
    )
    events = await _connector().fetch_alerts(300)
    assert sorted(e["external_id"] for e in events) == ["a", "b", "c", "d"]
    assert listing.call_count == 3


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_an_alert_is_raised_from_its_list_row_when_the_detail_fails(respx_mock: respx.MockRouter) -> None:
    _login(respx_mock)
    respx_mock.get("/api/v1/alerts").mock(return_value=httpx.Response(200, json={"items": [_row("a")]}))
    respx_mock.get("/api/v1/alerts/a").mock(return_value=httpx.Response(500))
    (event,) = await _connector().fetch_alerts(300)
    assert (event["severity"], event["hostname"], event["src_ip"], event["username"]) == ("high", "db1", "203.0.113.9", "root")


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_kavach_alerts_can_be_left_to_the_kavach_connector(respx_mock: respx.MockRouter) -> None:
    _login(respx_mock)
    _detail(respx_mock, module="kavach")
    respx_mock.get("/api/v1/alerts").mock(return_value=httpx.Response(200, json={"items": [_row("a")]}))
    assert len(await _connector().fetch_alerts(300)) == 1
    assert await _connector(skip_kavach=True).fetch_alerts(300) == []


@pytest.mark.asyncio
@respx.mock(base_url=URL)
async def test_an_unreachable_server_is_a_failed_poll_not_a_quiet_one(respx_mock: respx.MockRouter) -> None:
    respx_mock.post("/api/v1/auth/login").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(httpx.HTTPError):
        await _connector().fetch_alerts(300)


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "words"), [(401, "username/password"), (403, "may not read"), (429, "locked")])
@respx.mock(base_url=URL)
async def test_connection_test_says_what_is_wrong(respx_mock: respx.MockRouter, status: int, words: str) -> None:
    respx_mock.post("/api/v1/auth/login").mock(return_value=httpx.Response(status))
    result = await _connector().test_connection()
    assert result["success"] is False and words in result["error"]


@pytest.mark.asyncio
async def test_connection_test_reports_an_unreadable_certificate() -> None:
    result = await _connector(ca_cert="-----BEGIN CERTIFICATE-----\nnope\n-----END CERTIFICATE-----").test_connection()
    assert result["success"] is False and "certificate" in result["error"]
