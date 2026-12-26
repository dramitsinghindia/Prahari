"""prahari-sdk — Python client for Prahari.

Usage::

    from prahari_sdk import PrahariClient

    async with PrahariClient(base_url="https://soc.example.com", token="prahari_...") as client:
        alerts = await client.alerts.list(severity="critical")
"""

from .client import PrahariClient, PrahariError
from .models import (
    Alert,
    AlertFilters,
    AlertSeverity,
    AlertStatus,
    ApiKey,
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    Case,
    CaseFilters,
    CasePriority,
    CaseStatus,
    Connector,
    DetectionRule,
    Page,
    Playbook,
    PlaybookRun,
)

__all__ = [
    "PrahariClient",
    "PrahariError",
    "Alert",
    "AlertFilters",
    "AlertSeverity",
    "AlertStatus",
    "ApiKey",
    "ApiKeyCreateRequest",
    "ApiKeyCreateResponse",
    "Case",
    "CaseFilters",
    "CasePriority",
    "CaseStatus",
    "Connector",
    "DetectionRule",
    "Page",
    "Playbook",
    "PlaybookRun",
]

__version__ = "25.2.0"
