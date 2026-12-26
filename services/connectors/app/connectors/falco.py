"""Falco runtime detection for Linux and Kubernetes.

Falco pushes: its own ``http_output`` and falcosidekick's webhook output each POST
one JSON object per rule hit, and neither offers an API to poll. The events arrive
at the ingest service through the ``falco`` inbox template
(``services/ingest/internal/normalizer/templates/falco.yaml``), so this connector
fetches nothing. It is in the catalogue to say where Falco has to be pointed.
"""

from __future__ import annotations

from typing import Any

from app.connectors.base import BaseConnector, Capability, ConnectorSchema, OAuthHints

_SETUP = (
    "Falco sends its events to Prahari, so there is nothing to connect to. Under Connectors, "
    "Universal capture (push), create an address with the Falco template and give it to Falco."
)


class FalcoConnector(BaseConnector):
    """Falco runtime security events (Linux / Kubernetes)."""

    connector_id = "falco"
    connector_name = "Falco"
    connector_category = "siem"

    @classmethod
    def schema(cls) -> ConnectorSchema:
        return ConnectorSchema(
            connector_id=cls.connector_id,
            connector_name=cls.connector_name,
            category=cls.connector_category,
            description=f"Falco runtime security events for Linux and Kubernetes. {_SETUP}",
            docs_url="/docs/connectors/falco",
            fields=[],
            oauth=OAuthHints(supported_in_hosted=False),
        )

    @classmethod
    def capabilities(cls) -> tuple[Capability, ...]:
        return (Capability.PULL_ALERTS, Capability.PULL_LOGS)

    def __init__(self, **_settings: Any) -> None:
        """Accept and ignore the settings an earlier version stored."""

    async def test_connection(self) -> dict[str, Any]:
        return {"success": False, "connector": self.connector_id, "error": _SETUP}

    async def fetch_alerts(self, since_seconds: int = 300) -> list[dict[str, Any]]:
        return []

    # Falco's priority ladder follows syslog severities, in which EMERGENCY
    # and ALERT outrank CRITICAL. Falco publishes a distinct CRITICAL, so all
    # three share Prahari's top tier rather than collapsing into ``high``.
    _PRIORITY_SEVERITY = {
        "EMERGENCY": "critical",
        "ALERT": "critical",
        "CRITICAL": "critical",
        "ERROR": "medium",
        "WARNING": "low",
        "WARN": "low",
        "NOTICE": "info",
        "INFO": "info",
        "INFORMATIONAL": "info",
        "DEBUG": "info",
    }

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        priority = (raw.get("priority") or "INFORMATIONAL").upper()
        severity = self._PRIORITY_SEVERITY.get(priority, "info")

        rule = raw.get("rule") or "Falco rule"
        output = raw.get("output") or ""
        fields = raw.get("output_fields") or {}

        # Best-effort identity extraction from common Falco rule fields.
        # ``user.name`` is set by container / process rules; ``k8s.ns.name``
        # is set by every K8s-aware rule.
        user = fields.get("user.name") or fields.get("user")
        hostname = raw.get("hostname") or fields.get("container.name") or fields.get("k8s.pod.name")
        namespace = fields.get("k8s.ns.name")
        container = fields.get("container.id") or fields.get("container.name")

        event_id = raw.get("uuid") or raw.get("id") or f"{raw.get('time', '')}-{rule}"

        return {
            "source": self.connector_id,
            "external_id": f"falco-{event_id}",
            "title": f"Falco: {rule}",
            "description": output[:500],
            "severity": severity,
            "actor": user,
            "actor_email": None,
            "src_ip": fields.get("fd.cip") or fields.get("fd.rip"),
            "hostname": hostname,
            "namespace": namespace,
            "container_id": container,
            "event_type": f"falco.{rule.lower().replace(' ', '_')}",
            "raw_event": raw,
            "created_at": raw.get("time") or raw.get("output_time"),
        }
