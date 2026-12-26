"""OpenSearch connector: Security Analytics and Alerting alerts.

OpenSearch raises alerts in two places, and a cluster may have either plugin:

* **Security Analytics** (Sigma detectors): ``/_plugins/_security_analytics/alerts``
  answers for one detector at a time. The alert names no host or user, only a
  finding, so its findings are read too: they carry the rule, its ATT&CK tags and
  the log record that matched.
* **Alerting** (monitors): ``/_plugins/_alerting/monitors/alerts``.

Both are asked for newest first and read back to the cursor. Severity is the
trigger's, 1 (highest) to 5. An alert in the ``ERROR`` state says a monitor could
not run, which is the cluster's health and not a detection, so it is left out.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog

from app.connectors._tls import TLS_FIELDS, tls_verify
from app.connectors.base import BaseConnector, Capability, ConnectorSchema, Field, _parse_checkpoint_time

logger = structlog.get_logger()

_SECURITY = "/_plugins/_security_analytics"
_ALERTING = "/_plugins/_alerting/monitors/alerts"
_PAGE = 200
_MAX_PAGES = 50
_FINDINGS_PER_READ = 50
_STATES = {"ACTIVE", "ACKNOWLEDGED", "COMPLETED"}
_SEVERITY = {"1": "critical", "2": "high", "3": "medium", "4": "low", "5": "info"}
_LEVELS = ("critical", "high", "medium", "low", "informational")

#: Prahari's name -> where the matched record may carry it, in ECS and in common use.
_FACTS = {
    "hostname": ("host.name", "host.hostname", "hostname", "winlog.computer_name", "agent.name"),
    "username": ("user.name", "username", "winlog.event_data.TargetUserName", "winlog.event_data.User"),
    "src_ip": ("source.ip", "src_ip", "client.ip", "srcip"),
    "dst_ip": ("destination.ip", "dst_ip", "server.ip", "dstip"),
    "process_name": ("process.name",),
    "command_line": ("process.command_line", "winlog.event_data.CommandLine"),
    "file_path": ("file.path",),
    "sha256": ("file.hash.sha256", "process.hash.sha256"),
}


def _at(record: Any, path: str) -> Any:
    """Read a dotted path, whether the record nests it or keeps the dots in its key."""
    if not isinstance(record, dict):
        return None
    if path in record:
        return record[path]
    head, dot, rest = path.partition(".")
    return _at(record.get(head), rest) if dot else None


def _instant(value: Any) -> datetime | None:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value / 1000, UTC)
    return _parse_checkpoint_time(str(value or ""))


class OpenSearchConnector(BaseConnector):
    """OpenSearch alerts."""

    connector_id = "opensearch"
    connector_name = "OpenSearch"
    connector_category = "siem"

    checkpoint_time_field = ("row_time",)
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
            description="OpenSearch alerts from Security Analytics detectors and Alerting monitors, with the record that matched.",
            docs_url="/docs/connectors/opensearch",
            fields=[
                Field("base_url", "string", "OpenSearch URL", placeholder="https://opensearch.example.internal:9200"),
                Field("username", "string", "Username", help_text="A user with read access to Security Analytics and Alerting."),
                Field("password", "secret", "Password"),
                *TLS_FIELDS,
            ],
        )

    def __init__(self, base_url: str, username: str, password: str, ca_cert: str = "", verify_tls: bool = True):
        self._base_url = base_url.strip().rstrip("/")
        self._auth = (username, password)
        self._ca_cert = ca_cert
        self._verify_tls = verify_tls

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=30.0, auth=self._auth, base_url=self._base_url, verify=tls_verify(self._verify_tls, self._ca_cert))

    async def _detectors(self, client: httpx.AsyncClient) -> dict[str, str] | None:
        """Detector id -> name, or None when the plugin is not installed."""
        resp = await client.post(f"{_SECURITY}/detectors/_search", json={"query": {"match_all": {}}, "size": 1000})
        if _missing(resp):
            return None
        resp.raise_for_status()
        return {hit["_id"]: str(_at(hit, "_source.name") or hit["_id"]) for hit in resp.json()["hits"]["hits"]}

    async def test_connection(self) -> dict[str, Any]:
        result: dict[str, Any] = {"success": False, "connector": self.connector_id}
        try:
            async with self._client() as client:
                detectors = await self._detectors(client)
                monitors = await client.get(_ALERTING, params={"size": 1})
                if not _missing(monitors):
                    monitors.raise_for_status()
                elif detectors is None:
                    return {**result, "error": "neither the Security Analytics nor the Alerting plugin answered; check the URL"}
            return {**result, "success": True, "detectors": len(detectors or {})}
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            reason = {
                401: "authentication failed; check username/password",
                403: "this user may not read alerts; give it the roles security_analytics_read_access and alerting_read_access",
            }.get(status, f"unexpected status {status}")
            return {**result, "error": reason}
        except httpx.RequestError as exc:
            return {**result, "error": f"network error: {exc}"}
        except (KeyError, TypeError, ValueError) as exc:
            return {**result, "error": f"the reply was not OpenSearch's; check the URL and certificate: {exc}"}

    async def fetch_alerts(self, since_seconds: int = 300) -> list[dict[str, Any]]:
        """New alerts since the cursor. A failed read raises, so the poll is recorded as failed."""
        oldest = datetime.now(UTC) - timedelta(seconds=self.contiguous_since_seconds(since_seconds))
        rows: list[dict[str, Any]] = []
        async with self._client() as client:
            for detector_id, name in (await self._detectors(client) or {}).items():
                rows += await self._read(client, f"{_SECURITY}/alerts", {"detector_id": detector_id}, oldest, {"detector_name": name})
            rows += await self._read(client, _ALERTING, {}, oldest, {})
            fresh = self.apply_checkpoint(rows)
            findings = await self._findings(client, [f for row in fresh for f in (row.get("finding_ids") or [])[:1]])
        return [self.normalize({**row, "finding": findings.get((row.get("finding_ids") or [""])[0])}) for row in fresh]

    async def _read(
        self, client: httpx.AsyncClient, path: str, params: dict[str, Any], oldest: datetime, extra: dict[str, Any]
    ) -> list[dict[str, Any]]:
        order = {"sortString": "start_time", "sortOrder": "desc", "size": _PAGE}
        rows: dict[str, dict[str, Any]] = {}
        for page_number in range(_MAX_PAGES):
            resp = await client.get(path, params={**params, **order, "startIndex": page_number * _PAGE})
            if page_number == 0 and _missing(resp):
                return []
            resp.raise_for_status()
            page = resp.json()["alerts"]
            reached_window_start = False
            for alert in page:
                started = _instant(alert.get("start_time"))
                if started is None:
                    continue
                if started < oldest:
                    reached_window_start = True
                    break
                if alert.get("state") in _STATES:
                    rows[str(alert["id"])] = {**alert, **extra, "row_time": started.isoformat()}
            if reached_window_start or len(page) < _PAGE:
                break
        else:
            logger.warning("connector.paging.page_cap_reached", feed="opensearch.alerts", pages=_MAX_PAGES, rows=len(rows))
        return list(rows.values())

    async def _findings(self, client: httpx.AsyncClient, ids: list[str]) -> dict[str, dict[str, Any]]:
        """The findings behind these alerts. An alert is raised without its finding rather than lost."""
        found: dict[str, dict[str, Any]] = {}
        for start in range(0, len(ids), _FINDINGS_PER_READ):
            chunk = ids[start : start + _FINDINGS_PER_READ]
            try:
                resp = await client.get(f"{_SECURITY}/findings/_search", params={"findingIds": ",".join(chunk), "size": len(chunk)})
                resp.raise_for_status()
                found.update({finding["id"]: finding for finding in resp.json()["findings"]})
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                logger.warning("opensearch.findings_failed", findings=len(chunk), error=str(exc))
        return found

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        finding = raw.get("finding") or {}
        rules = finding.get("queries") or []
        tags = [str(tag).lower() for rule in rules for tag in rule.get("tags") or []]
        documents = finding.get("document_list") or [{}]
        try:
            record = json.loads(documents[0].get("document") or "{}")
        except (TypeError, ValueError):
            record = {}
        severity = _SEVERITY.get(str(raw.get("severity") or "")) or next((level for level in _LEVELS if level in tags), "medium")
        origin = raw.get("detector_name") or raw.get("monitor_name") or "OpenSearch"
        title = next((str(rule["name"]) for rule in rules if rule.get("name")), None) or raw.get("trigger_name") or origin
        event = {
            "source": self.connector_id,
            "category": self.connector_category,
            "event_type": "opensearch_alert",
            "severity": "info" if severity == "informational" else severity,
            "title": title,
            "description": f"{'Detector' if raw.get('detector_id') else 'Monitor'} {origin}, trigger {raw.get('trigger_name')}.",
            "external_id": raw.get("id"),
            "rule_id": next((rule.get("id") for rule in rules), None) or raw.get("trigger_id"),
            "timestamp": raw.get("row_time"),
            "mitre_techniques": sorted({t.removeprefix("attack.").upper() for t in tags if t.startswith("attack.t") and t[8:9].isdigit()}),
            "raw_event": {**raw, "finding": {**finding, "document": record}} if finding else raw,
        }
        for name, paths in _FACTS.items():
            event[name] = next((v for v in (_at(record, p) for p in paths) if v not in (None, "", [])), None)
        return {key: value for key, value in event.items() if value not in (None, "", [])}


def _missing(resp: httpx.Response) -> bool:
    """A cluster without the plugin answers 400 `no handler found` or 404."""
    return resp.status_code == 404 or resp.status_code == 400 and "no handler found" in resp.text
