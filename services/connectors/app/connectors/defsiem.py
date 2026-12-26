"""DefSIEM connector: alerts from a DefSIEM server's REST API.

DefSIEM (https://github.com/dramitsinghindia/defsiem) is a SIEM for closed
networks. It has already decoded, matched and correlated the event, so this
connector pulls its alerts and leaves its raw events where they are.

Reading the window
------------------
``GET /api/v1/alerts`` is newest first with ``limit``/``offset`` and takes its
window in whole hours. The read asks for the hours that cover the cursor, stops
at the first alert older than it, and leaves the rest to the checkpoint. An
alert raised while the pages are being read pushes the others down one place, so
a row can be seen twice but never missed; the repeat is dropped by id.

The list carries no ATT&CK mapping and no event, so each new alert is read once
more from ``/api/v1/alerts/{id}``. An alert whose detail cannot be read is
raised from its list row rather than lost.

Signing in
----------
DefSIEM issues an eight-hour token for a username and password and writes every
sign-in to its audit log. The token is kept for the life of the process, so a
one-minute poll does not fill that log. The ``viewer`` role is enough.

Severity is DefSIEM's own five tiers and needs no translation.
"""

from __future__ import annotations

import asyncio
import ssl
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import httpx
import structlog

from app.connectors.base import BaseConnector, Capability, ConnectorSchema, Field, _parse_checkpoint_time

logger = structlog.get_logger()

_SEVERITIES = ("info", "low", "medium", "high", "critical")
_PAGE = 500
_MAX_PAGES = 40
_DETAIL_CONCURRENCY = 8
#: DefSIEM accepts no window longer than 90 days.
_MAX_HOURS = 24 * 90
#: DefSIEM's rules for alerts Kavach EDR forwarded to it.
_KAVACH_MODULE = "kavach"

#: (url, username, password) -> (token, monotonic expiry).
_tokens: dict[tuple[str, str, str], tuple[str, float]] = {}


def _at(record: Any, *path: str) -> Any:
    for key in path:
        record = record.get(key) if isinstance(record, dict) else None
    return record if record not in ("", [], {}) else None


class DefSIEMConnector(BaseConnector):
    """Polls a DefSIEM server for alerts."""

    connector_id = "defsiem"
    connector_name = "DefSIEM"
    connector_category = "siem"

    checkpoint_time_field = ("timestamp",)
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
            description="DefSIEM alerts: rule and correlation hits with their host, user, addresses and ATT&CK technique.",
            docs_url="/docs/connectors/defsiem",
            fields=[
                Field("base_url", "string", "DefSIEM URL", placeholder="https://siem.example.internal:8443"),
                Field("username", "string", "Username", help_text="A dedicated DefSIEM user. The viewer role is enough."),
                Field("password", "secret", "Password"),
                Field(
                    "ca_cert",
                    "textarea",
                    "CA Certificate",
                    required=False,
                    placeholder="-----BEGIN CERTIFICATE-----",
                    help_text="DefSIEM signs its own certificate. Paste its CA from /var/lib/defsiem/pki/ca.pem.",
                ),
                Field(
                    "min_severity",
                    "select",
                    "Minimum Severity",
                    required=False,
                    default="medium",
                    help_text="DefSIEM raises a low alert for every failed login, and a higher one when they add up.",
                    options=[{"value": s, "label": s.capitalize()} for s in _SEVERITIES],
                ),
                Field(
                    "skip_kavach",
                    "boolean",
                    "Skip Kavach EDR Alerts",
                    required=False,
                    default=False,
                    help_text="Turn on when Kavach is connected here as well (Wazuh connector), so its alerts do not arrive twice.",
                ),
                Field(
                    "verify_tls",
                    "boolean",
                    "Verify TLS Certificate",
                    required=False,
                    default=True,
                    help_text="Leave on and paste the CA certificate above. Off is for a lab only.",
                ),
            ],
        )

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        ca_cert: str = "",
        min_severity: str = "medium",
        skip_kavach: bool = False,
        verify_tls: bool = True,
    ):
        self._base_url = base_url.strip().rstrip("/")
        self._username = username
        self._password = password
        self._ca_cert = (ca_cert or "").strip()
        floor = _SEVERITIES.index(min_severity) if min_severity in _SEVERITIES else 2
        self._severities = _SEVERITIES[floor:]
        self._skip_kavach = bool(skip_kavach)
        self._verify_tls = bool(verify_tls)

    # ---- transport ----------------------------------------------------

    def _client(self) -> httpx.AsyncClient:
        verify: bool | ssl.SSLContext = self._verify_tls
        if self._verify_tls and self._ca_cert:
            verify = ssl.create_default_context(cadata=self._ca_cert)
        return httpx.AsyncClient(timeout=30.0, verify=verify)

    async def _token(self, client: httpx.AsyncClient, *, fresh: bool = False) -> str:
        key = (self._base_url, self._username, self._password)
        token, expires = _tokens.get(key, ("", 0.0))
        if token and not fresh and time.monotonic() < expires:
            return token
        resp = await client.post(
            f"{self._base_url}/api/v1/auth/login",
            json={"username": self._username, "password": self._password},
        )
        resp.raise_for_status()
        body = resp.json()
        lifetime = float(body.get("expires_in") or 0)
        _tokens[key] = (str(body["token"]), time.monotonic() + max(0.0, lifetime - 300))
        return str(body["token"])

    async def _get(self, client: httpx.AsyncClient, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET with the cached token, signing in again once if it was refused."""
        for fresh in (False, True):
            token = await self._token(client, fresh=fresh)
            resp = await client.get(f"{self._base_url}{path}", params=params, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 401:
                break
        resp.raise_for_status()
        return resp.json()

    # ---- runtime ------------------------------------------------------

    async def test_connection(self) -> dict[str, Any]:
        result: dict[str, Any] = {"success": False, "connector": self.connector_id}
        try:
            async with self._client() as client:
                await self._token(client, fresh=True)
                await self._get(client, "/api/v1/alerts", {"limit": 1})
            return {**result, "success": True}
        except ssl.SSLError as exc:
            return {**result, "error": f"the CA certificate could not be read: {exc}"}
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            reason = {
                401: "authentication failed; check username/password",
                403: "this user may not read alerts",
                429: "DefSIEM has locked this user out after failed sign-ins; try again later",
            }.get(status, f"unexpected status {status}")
            return {**result, "error": reason}
        except httpx.RequestError as exc:
            return {**result, "error": f"network error: {exc}"}
        except (KeyError, TypeError, ValueError):
            return {**result, "error": "the reply was not DefSIEM's; check the URL"}

    async def fetch_alerts(self, since_seconds: int = 300) -> list[dict[str, Any]]:
        """New alerts since the cursor. A failed opening read raises, so the poll is recorded as failed."""
        window = self.checkpointed_since_seconds(since_seconds)
        oldest = datetime.now(UTC) - timedelta(seconds=window)
        params = {
            "hours": min(_MAX_HOURS, int(window // 3600) + 1),
            "severity": ",".join(self._severities),
            "limit": _PAGE,
        }
        rows: dict[str, dict[str, Any]] = {}
        async with self._client() as client:
            for page_number in range(_MAX_PAGES):
                try:
                    body = await self._get(client, "/api/v1/alerts", {**params, "offset": page_number * _PAGE})
                    page = body["items"]
                except (httpx.HTTPError, KeyError, TypeError, ValueError):
                    if page_number == 0:
                        raise
                    # Newest first: what is missing is older than what was read, and
                    # advancing past it would lose it. Raise nothing this poll.
                    logger.warning("connector.paging.next_page_failed", feed="defsiem.alerts", rows=len(rows))
                    return []
                reached_window_start = False
                for item in page:
                    # The list calls it `ts`, the alert itself `timestamp`.
                    row = {**item, "timestamp": item.get("ts")}
                    stamp = _parse_checkpoint_time(str(row["timestamp"] or ""))
                    if stamp is not None and stamp < oldest:
                        reached_window_start = True
                        break
                    rows.setdefault(str(item.get("id")), row)
                if reached_window_start or len(page) < _PAGE:
                    break
            else:
                logger.warning(
                    "connector.paging.page_cap_reached",
                    feed="defsiem.alerts",
                    pages=_MAX_PAGES,
                    rows=len(rows),
                    detail="older alerts in this window were not read; raise the minimum severity",
                )

            limit = asyncio.Semaphore(_DETAIL_CONCURRENCY)

            async def detail(row: dict[str, Any]) -> dict[str, Any]:
                async with limit:
                    try:
                        full = await self._get(client, f"/api/v1/alerts/{quote(str(row['id']), safe='')}")
                    except (httpx.HTTPError, ValueError) as exc:
                        logger.warning("defsiem.alert_detail_failed", alert_id=row.get("id"), error=str(exc))
                        return row
                return {**full, "summary": row.get("summary")} if isinstance(full, dict) else row

            alerts = await asyncio.gather(*(detail(row) for row in self.apply_checkpoint(list(rows.values()))))
        if self._skip_kavach:
            alerts = [a for a in alerts if _at(a, "data", "event", "module") != _KAVACH_MODULE]
        return [self.normalize(alert) for alert in alerts]

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Project an alert, or its list row when the detail was unreadable."""
        rule = _at(raw, "rule") or {}
        severity = str(rule.get("severity") or raw.get("severity") or "").lower()
        title = rule.get("summary") or raw.get("summary") or rule.get("name") or raw.get("rule_name") or "DefSIEM alert"
        correlation = _at(raw, "correlation") or {}
        description = rule.get("description") or raw.get("rule_name") or title
        if correlation.get("count"):
            description = f"{description} {correlation['count']} events in {correlation.get('span_seconds', 0):g} seconds."
        name = _at(rule, "name")
        # When it happened, else when DefSIEM raised it. DefSIEM writes `+0000`,
        # which ingest cannot parse and would replace with the time of arrival.
        when = _parse_checkpoint_time(str(raw.get("event_time") or raw.get("timestamp") or ""))
        event = {
            "source": self.connector_id,
            "category": "siem",
            "event_type": "defsiem_alert",
            "severity": severity if severity in _SEVERITIES else "medium",
            "title": title,
            "description": description if not name or name in description else f"{name}. {description}",
            "external_id": raw.get("id"),
            "rule_id": rule.get("id") or raw.get("rule_id"),
            "timestamp": when.isoformat() if when else None,
            "mitre_techniques": _at(rule, "mitre", "techniques") or [],
            "mitre_tactics": _at(rule, "mitre", "tactics") or [],
            "hostname": _at(raw, "host", "hostname") if isinstance(raw.get("host"), dict) else raw.get("host"),
            "username": _at(raw, "user", "name") or raw.get("user_name"),
            "src_ip": _at(raw, "source", "ip") or raw.get("source_ip"),
            "dst_ip": _at(raw, "destination", "ip"),
            "process_name": _at(raw, "process", "name"),
            "process_path": _at(raw, "process", "executable"),
            "command_line": _at(raw, "process", "command_line"),
            "parent_process": _at(raw, "process", "parent", "name"),
            "file_path": _at(raw, "file", "path"),
            "sha256": _at(raw, "file", "hash", "sha256"),
            "sha1": _at(raw, "file", "hash", "sha1"),
            "md5": _at(raw, "file", "hash", "md5"),
            "raw_event": raw,
        }
        return {key: value for key, value in event.items() if value is not None}
