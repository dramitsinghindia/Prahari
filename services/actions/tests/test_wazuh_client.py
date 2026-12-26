"""Kavach EDR responses through the Wazuh manager API.

The replies are the shapes a Wazuh 4.14.12 manager returned while this client
isolated a real agent, ended a process on it, quarantined a file and released it.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx
from app.clients.wazuh_client import WazuhActionError, WazuhClient
from app.live_actions.models import LiveActionRequest, LiveActionStatus
from app.live_actions.vendor_breadth import WazuhIsolateHost, WazuhKillProcess
from app.services.credential_resolver import resolve_params
from app.services.verification import _probe_isolate

MANAGER, INDEXER = "https://manager.test:55000", "https://indexer.test:9200"
SAVED = {
    "indexer_url": INDEXER,
    "username": "reader",
    "password": "r",
    "manager_url": MANAGER,
    "manager_username": "responder",
    "manager_password": "p",
}


def _client() -> WazuhClient:
    return WazuhClient(
        manager_url=MANAGER, username="responder", password="p", indexer_url=INDEXER, indexer_username="reader", indexer_password="r"
    )


def _agent(agent_id: str = "002", name: str = "pc1", platform: str = "ubuntu", status: str = "active") -> dict[str, Any]:
    return {"id": agent_id, "name": name, "status": status, "os": {"platform": platform}}


def _manager(router: respx.MockRouter, *agents: dict[str, Any], sent: bool = True) -> respx.Route:
    router.post(f"{MANAGER}/security/user/authenticate").mock(return_value=httpx.Response(200, json={"data": {"token": "jwt"}, "error": 0}))
    router.get(f"{MANAGER}/agents").mock(
        return_value=httpx.Response(200, json={"data": {"affected_items": list(agents), "total_affected_items": len(agents)}, "error": 0})
    )
    refused = {"error": {"code": 1707, "message": "Cannot send request, agent is not active"}, "id": ["002"]}
    data = {"total_affected_items": int(sent), "failed_items": [] if sent else [refused]}
    return router.put(f"{MANAGER}/active-response").mock(return_value=httpx.Response(200, json={"data": data, "error": 0 if sent else 1}))


def _sent(route: respx.Route) -> dict[str, Any]:
    return json.loads(route.calls.last.request.content)


@pytest.mark.asyncio
@respx.mock
async def test_isolate_and_release(respx_mock: respx.MockRouter) -> None:
    route = _manager(respx_mock, _agent())
    result = await _client().contain_host("pc1")
    assert _sent(route) == {"command": "!isolate-host"}
    assert route.calls.last.request.url.params["agents_list"] == "002"
    assert route.calls.last.request.headers["authorization"] == "Bearer jwt"
    assert result["sent"] is True
    await _client().lift_containment("pc1")
    assert _sent(route) == {"command": "!isolate-host", "arguments": ["release"]}


@pytest.mark.asyncio
@respx.mock
async def test_windows_runs_the_windows_scripts(respx_mock: respx.MockRouter) -> None:
    route = _manager(respx_mock, _agent(platform="windows"))
    await _client().contain_host("pc1")
    assert _sent(route)["command"] == "!isolate-host.cmd"
    await _client().quarantine_file("pc1", r"C:\Users\a\evil.exe")
    assert _sent(route) == {
        "command": "!edr-response.cmd",
        "arguments": ["quarantine"],
        "alert": {"data": {"win": {"eventdata": {"path": r"C:\Users\a\evil.exe"}}}},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agents", "why"),
    [
        ([], "no Wazuh agent"),
        ([_agent("000", "pc1")], "manager itself"),
        ([_agent(status="disconnected")], "not connected"),
        ([_agent("002"), _agent("003")], "2 connected agents"),
    ],
)
@respx.mock
async def test_an_uncertain_target_is_never_acted_on(respx_mock: respx.MockRouter, agents: list[dict[str, Any]], why: str) -> None:
    route = _manager(respx_mock, *agents)
    with pytest.raises(WazuhActionError, match=why):
        await _client().contain_host("pc1")
    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_a_stale_twin_does_not_block_the_live_machine(respx_mock: respx.MockRouter) -> None:
    route = _manager(respx_mock, _agent("001", status="disconnected"), _agent("002"))
    await _client().contain_host("pc1")
    assert route.calls.last.request.url.params["agents_list"] == "002"


@pytest.mark.asyncio
@respx.mock
async def test_the_managers_refusal_is_a_failure(respx_mock: respx.MockRouter) -> None:
    """The manager answers 200 when it could not send the command."""
    _manager(respx_mock, _agent(), sent=False)
    with pytest.raises(WazuhActionError, match="agent is not active"):
        await _client().contain_host("pc1")


@pytest.mark.asyncio
@pytest.mark.parametrize("pid", [None, "", "bash", "/usr/bin/python3", "0", "1", "-9", "12;reboot"])
async def test_a_process_is_ended_by_number_only(pid: str | None) -> None:
    with pytest.raises(WazuhActionError, match="process id is required"):
        await _client().kill_process("pc1", pid)


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["", "evil.exe", "../etc/passwd", "/tmp/../etc/passwd", "/tmp/a\nb", "C:evil.exe", r"\\srv\share\x"])
async def test_a_file_needs_its_full_path(path: str) -> None:
    with pytest.raises(WazuhActionError, match="full file path"):
        await _client().quarantine_file("pc1", path)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["", "pc1;id=000", "pc 1", "a,b"])
async def test_a_host_name_cannot_carry_a_query(name: str) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = _manager(router, _agent())
        with pytest.raises(WazuhActionError, match="not an agent name"):
            await _client().contain_host(name)
        assert not route.called


@pytest.mark.asyncio
@pytest.mark.parametrize(("latest", "state"), [("100700", True), ("100701", False), ("100703", False), (None, None)])
@respx.mock
async def test_isolation_is_confirmed_by_the_endpoints_own_report(
    respx_mock: respx.MockRouter, latest: str | None, state: bool | None
) -> None:
    hits = [{"_source": {"rule": {"id": latest}}}] if latest else []
    respx_mock.post(f"{INDEXER}/wazuh-alerts-*/_search").mock(return_value=httpx.Response(200, json={"hits": {"hits": hits}}))
    assert await _probe_isolate("pc1", resolve_params("wazuh", SAVED)) is state


@pytest.mark.asyncio
@respx.mock
async def test_the_saved_connector_is_enough_to_act(respx_mock: respx.MockRouter) -> None:
    route = _manager(respx_mock, _agent())
    request = LiveActionRequest(
        vendor_id="wazuh", capability="kill_process", target="pc1", params=resolve_params("wazuh", SAVED, extra={"pid": 4242})
    )
    result = await WazuhKillProcess().execute(request)
    assert result.status is LiveActionStatus.SUCCEEDED
    assert _sent(route)["alert"] == {"data": {"win": {"eventdata": {"processId": "4242"}}}}


@pytest.mark.asyncio
async def test_a_connector_saved_for_reading_cannot_act() -> None:
    reading = {k: v for k, v in SAVED.items() if not k.startswith("manager_")}
    request = LiveActionRequest(vendor_id="wazuh", capability="isolate_host", target="pc1", params=resolve_params("wazuh", reading))
    result = await WazuhIsolateHost().execute(request)
    assert result.status is LiveActionStatus.FAILED
    assert "not configured" in result.summary
