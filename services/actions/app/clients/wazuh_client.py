"""Wazuh manager client: active response on one endpoint.

Kavach EDR (https://github.com/dramitsinghindia/edr-airgap-stack) installs two
response scripts on every endpoint, ``isolate-host`` and ``edr-response``, and
this client asks the Wazuh manager to run them. A plain Wazuh does not ship them:
the manager accepts the command there and the endpoint logs that it has no such
program. :meth:`isolation_state` is how the difference is seen.

Credentials, all from the tenant's saved Wazuh connector:

* ``wazuh_manager_url`` — the manager API, port 55000.
* ``wazuh_manager_username`` / ``wazuh_manager_password`` — an API user allowed
  ``agent:read`` and ``active-response:command``.
* ``wazuh_ca_cert`` — the PEM CA both services are signed by, when it is private.
* ``wazuh_indexer_url`` / ``_username`` / ``_password`` — used only to read back
  whether the endpoint reported the change.

The manager confirms that a command was sent, not that it worked. Every result
says "sent" for that reason.
"""

from __future__ import annotations

import re
import ssl
from typing import Any

import httpx
import structlog

logger = structlog.get_logger()

#: Kavach's own rules for what its response scripts report.
_ISOLATED, _RELEASED, _RESPONSE_FAILED = "100700", "100701", "100703"
_POSIX_PATH = re.compile(r"/[^\x00-\x1f]+")
_WINDOWS_PATH = re.compile(r"[A-Za-z]:\\[^\x00-\x1f\"<>|?*]+")


class WazuhActionError(RuntimeError):
    """The manager refused, or the endpoint cannot be acted on."""


class WazuhClient:
    def __init__(
        self,
        *,
        manager_url: str,
        username: str,
        password: str,
        ca_cert: str = "",
        verify_tls: bool = True,
        indexer_url: str = "",
        indexer_username: str = "",
        indexer_password: str = "",
    ) -> None:
        self._manager = manager_url.rstrip("/")
        self._auth = (username, password)
        self._indexer = indexer_url.rstrip("/")
        self._indexer_auth = (indexer_username, indexer_password)
        self._verify: bool | ssl.SSLContext = verify_tls
        if verify_tls and ca_cert.strip():
            self._verify = ssl.create_default_context(cadata=ca_cert)

    def _client(self) -> httpx.AsyncClient:
        # Over a 16 kbit/s site link the manager itself waits up to a minute.
        return httpx.AsyncClient(timeout=90.0, verify=self._verify, follow_redirects=False)

    async def _call(self, client: httpx.AsyncClient, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        resp = await client.request(method, f"{self._manager}{path}", **kwargs)
        if resp.status_code in (401, 403):
            raise WazuhActionError("the Wazuh manager refused the API user; it needs agent:read and active-response:command")
        resp.raise_for_status()
        body = resp.json()
        return body if isinstance(body, dict) else {}

    async def _agent(self, client: httpx.AsyncClient, headers: dict[str, str], hostname: str) -> dict[str, Any]:
        """The one connected agent with this name. Anything less certain is refused."""
        # The manager's query language reads , ; and () as operators.
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", hostname):
            raise WazuhActionError(f"{hostname!r} is not an agent name")
        body = await self._call(
            client, "GET", "/agents", headers=headers, params={"name": hostname, "select": "id,name,status,os.platform", "limit": 5}
        )
        agents = (body.get("data") or {}).get("affected_items") or []
        if not agents:
            raise WazuhActionError(f"no Wazuh agent is named {hostname}")
        if any(agent.get("id") == "000" for agent in agents):
            raise WazuhActionError(f"{hostname} is the Wazuh manager itself")
        active = [agent for agent in agents if agent.get("status") == "active"]
        if not active:
            raise WazuhActionError(f"{hostname} is not connected to the manager, so nothing can be sent to it")
        if len(active) > 1:
            raise WazuhActionError(f"{len(active)} connected agents are named {hostname}; act on one from the Wazuh console")
        return dict(active[0])

    async def _respond(self, hostname: str, script: str, argument: str | None = None, data: dict[str, Any] | None = None) -> dict[str, Any]:
        async with self._client() as client:
            login = await self._call(client, "POST", "/security/user/authenticate", auth=self._auth)
            headers = {"Authorization": f"Bearer {(login.get('data') or {}).get('token', '')}"}
            agent = await self._agent(client, headers, hostname)
            windows = (agent.get("os") or {}).get("platform") == "windows"
            body: dict[str, Any] = {"command": f"!{script}.cmd" if windows else f"!{script}"}
            if argument:
                body["arguments"] = [argument]
            if data:
                body["alert"] = {"data": data}
            reply = await self._call(client, "PUT", "/active-response", headers=headers, params={"agents_list": agent["id"]}, json=body)
        result = reply.get("data") or {}
        if result.get("total_affected_items") != 1:
            failed = result.get("failed_items") or [{}]
            reason = (failed[0].get("error") or {}).get("message") or reply.get("message") or "no reason given"
            raise WazuhActionError(f"the command was not sent to {hostname}: {reason}")
        logger.info("wazuh.active_response.sent", agent_id=agent["id"], hostname=hostname, command=body["command"], argument=argument)
        return {"agent_id": agent["id"], "hostname": agent.get("name"), "command": body["command"], "argument": argument, "sent": True}

    # ---- verbs ----------------------------------------------------------

    async def contain_host(self, hostname: str) -> dict[str, Any]:
        """Cut an endpoint off from everything but its own EDR servers."""
        return await self._respond(hostname, "isolate-host")

    async def lift_containment(self, hostname: str) -> dict[str, Any]:
        return await self._respond(hostname, "isolate-host", "release")

    async def kill_process(self, hostname: str, pid: Any) -> dict[str, Any]:
        """End one process, by number only.

        Given a name, the endpoint script on Linux matches it as a pattern against
        every command line and kills them all.
        """
        if not str(pid or "").isdigit() or int(str(pid)) <= 1:
            raise WazuhActionError("a process id is required; a name could end more than the one process")
        # Both scripts look for the id where a Windows alert keeps it.
        return await self._respond(hostname, "edr-response", "kill", {"win": {"eventdata": {"processId": str(int(str(pid)))}}})

    async def quarantine_file(self, hostname: str, file_path: str) -> dict[str, Any]:
        path = str(file_path or "").strip()
        if not (_POSIX_PATH.fullmatch(path) or _WINDOWS_PATH.fullmatch(path)) or ".." in re.split(r"[\\/]", path):
            raise WazuhActionError("a full file path is required")
        return await self._respond(hostname, "edr-response", "quarantine", {"win": {"eventdata": {"path": path}}})

    # ---- read-back ------------------------------------------------------

    async def isolation_state(self, hostname: str) -> bool | None:
        """Whether the endpoint itself last reported being isolated.

        ``None`` until it has said anything: the report travels back over the same
        slow link, so silence straight after the command is not a failure.
        """
        if not (self._indexer and self._indexer_auth[0]):
            return None
        query = {
            "size": 1,
            "sort": [{"@timestamp": {"order": "desc"}}],
            "_source": ["rule.id"],
            "query": {
                "bool": {
                    "filter": [
                        {"term": {"agent.name": hostname}},
                        {"terms": {"rule.id": [_ISOLATED, _RELEASED, _RESPONSE_FAILED]}},
                        {"range": {"@timestamp": {"gte": "now-10m"}}},
                    ]
                }
            },
        }
        async with self._client() as client:
            resp = await client.post(f"{self._indexer}/wazuh-alerts-*/_search", auth=self._indexer_auth, json=query)
        resp.raise_for_status()
        hits = ((resp.json().get("hits") or {}).get("hits")) or []
        if not hits:
            return None
        latest = str((((hits[0].get("_source") or {}).get("rule")) or {}).get("id"))
        return latest == _ISOLATED
