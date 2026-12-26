"""CrowdSec connector: alerts from a CrowdSec Local API.

``GET /v1/alerts`` is open to a *machine* account, not to a bouncer key, so the
connector signs in as one (``cscli machines add prahari``). The token lasts an
hour and is kept until then.

An alert is CrowdSec's judgement that an address attacked something. Entries that
only record a ban are left out: a blocklist download, the community list, and a
ban an administrator typed.

Severity: CrowdSec gives an alert none. An exploit attempt starts at high and
anything else at medium, and each drops one step when CrowdSec has already banned
the address, because someone still needs to see it and it is no longer urgent.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog

from app.connectors._tls import TLS_FIELDS, tls_verify
from app.connectors.base import BaseConnector, Capability, ConnectorSchema, Field, _parse_checkpoint_time

logger = structlog.get_logger()

#: Decision origins that are lists or people, not detections.
_NOT_DETECTED = {"capi", "lists", "cscli", "cscli-import", "console"}
_EXPLOIT = ("cve", "exploit", "backdoor", "rce", "sqli", "xss", "path-traversal", "log4j", "vpatch")
_TECHNIQUES = (
    (_EXPLOIT, "T1190"),
    (("-bf", "bruteforce", "user-enum"), "T1110"),
    (("scan", "probing", "crawl", "sensitive-files", "bad-user-agent"), "T1595"),
)

#: (url, machine, password) -> (token, monotonic expiry).
_tokens: dict[tuple[str, str, str], tuple[str, float]] = {}


class CrowdSecConnector(BaseConnector):
    """CrowdSec Local API alerts."""

    connector_id = "crowdsec"
    connector_name = "CrowdSec"
    connector_category = "network"

    checkpoint_time_field = ("created_at",)
    checkpoint_id_field = ("id",)

    @classmethod
    def capabilities(cls) -> tuple[Capability, ...]:
        return (Capability.PULL_ALERTS,)

    @classmethod
    def schema(cls) -> ConnectorSchema:
        return ConnectorSchema(
            connector_id=cls.connector_id,
            connector_name=cls.connector_name,
            category=cls.connector_category,
            description="CrowdSec alerts: which address attacked which server, how, and whether it is banned.",
            docs_url="/docs/connectors/crowdsec",
            fields=[
                Field("base_url", "string", "Local API URL", placeholder="http://crowdsec.example.internal:8080"),
                Field("machine_id", "string", "Machine Name", help_text="Made with: cscli machines add prahari --auto -f -"),
                Field("password", "secret", "Password"),
                *TLS_FIELDS,
            ],
        )

    def __init__(self, base_url: str, machine_id: str, password: str, ca_cert: str = "", verify_tls: bool = True):
        self._base_url = base_url.strip().rstrip("/")
        self._machine_id = machine_id.strip()
        self._password = password
        self._ca_cert = ca_cert
        self._verify_tls = verify_tls

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=30.0, verify=tls_verify(self._verify_tls, self._ca_cert))

    async def _token(self, client: httpx.AsyncClient, *, fresh: bool = False) -> str:
        key = (self._base_url, self._machine_id, self._password)
        token, expires = _tokens.get(key, ("", 0.0))
        if token and not fresh and time.monotonic() < expires:
            return token
        resp = await client.post(f"{self._base_url}/v1/watchers/login", json={"machine_id": self._machine_id, "password": self._password})
        resp.raise_for_status()
        body = resp.json()
        until = _parse_checkpoint_time(str(body.get("expire") or ""))
        lifetime = (until - datetime.now(UTC)).total_seconds() if until else 0.0
        _tokens[key] = (str(body["token"]), time.monotonic() + max(0.0, lifetime - 300))
        return str(body["token"])

    async def _alerts(self, client: httpx.AsyncClient, params: dict[str, Any]) -> list[dict[str, Any]]:
        for fresh in (False, True):
            token = await self._token(client, fresh=fresh)
            resp = await client.get(f"{self._base_url}/v1/alerts", params=params, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 401:
                break
        resp.raise_for_status()
        return resp.json() or []

    async def test_connection(self) -> dict[str, Any]:
        result: dict[str, Any] = {"success": False, "connector": self.connector_id}
        try:
            async with self._client() as client:
                await self._token(client, fresh=True)
                await self._alerts(client, {"limit": 1})
            return {**result, "success": True}
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            reason = "check the machine name and password" if status in (401, 403) else f"unexpected status {status}"
            return {**result, "error": f"CrowdSec refused: {reason}"}
        except httpx.RequestError as exc:
            return {**result, "error": f"network error: {exc}"}
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            return {**result, "error": f"the reply was not CrowdSec's; check the URL and certificate: {exc}"}

    async def fetch_alerts(self, since_seconds: int = 300) -> list[dict[str, Any]]:
        """New alerts since the cursor. A failed read raises, so the poll is recorded as failed."""
        window = self.contiguous_since_seconds(since_seconds)
        oldest = datetime.now(UTC) - timedelta(seconds=window)
        async with self._client() as client:
            # A limit of 0 is every alert in the window, which the window bounds.
            rows = await self._alerts(client, {"since": f"{window}s", "limit": 0, "include_capi": "false"})
        kept = []
        for row in self.apply_checkpoint(rows):
            created = _parse_checkpoint_time(str(row.get("created_at") or ""))
            origins = {str(d.get("origin") or "").lower() for d in row.get("decisions") or []}
            if (created is None or created >= oldest) and not origins & _NOT_DETECTED and row.get("kind") != "cscli":
                kept.append(self.normalize(row))
        return kept

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        scenario = str(raw.get("scenario") or "unknown")
        source = raw.get("source") or {}
        exploit = any(word in scenario.lower() for word in _EXPLOIT)
        banned = bool(raw.get("decisions")) and not raw.get("simulated")
        severity = ("medium" if banned else "high") if exploit else ("low" if banned else "medium")
        facts: dict[str, str] = {}
        for event in raw.get("events") or []:
            facts.update({str(m.get("key")): str(m.get("value")) for m in event.get("meta") or []})
        address = source.get("ip") or (source.get("value") if str(source.get("scope")).lower() == "ip" else None)
        done = (raw.get("decisions") or [{}])[0].get("type") if banned else None
        name = scenario.rpartition("/")[2]
        event = {
            "source": self.connector_id,
            "category": self.connector_category,
            "event_type": "crowdsec_alert",
            "severity": severity,
            "title": f"CrowdSec: {name} from {source.get('value') or 'an unknown source'}",
            "description": f"{raw.get('message') or scenario}." + (f" CrowdSec's decision: {done}." if done else " Nothing was blocked."),
            "external_id": str(raw.get("uuid") or raw.get("id") or ""),
            "rule_id": scenario,
            "timestamp": raw.get("start_at") or raw.get("created_at"),
            "mitre_techniques": [t for words, t in _TECHNIQUES if any(w in scenario.lower() for w in words)][:1],
            "hostname": facts.get("machine") or raw.get("machine_id"),
            "username": facts.get("target_user"),
            "src_ip": address,
            "url": facts.get("http_path"),
            "raw_event": raw,
        }
        return {key: value for key, value in event.items() if value not in (None, "", [])}
