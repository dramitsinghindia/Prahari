"""Enriching an alert reads the CA bundle once per process, not once per call."""

from __future__ import annotations

import ssl
from typing import Any

import pytest
from app.core.internal_http import internal_tls
from app.tools import enrichment


async def test_repeated_enrichment_loads_the_trust_store_once(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setattr(enrichment, "_ENRICHMENT_URL", "http://127.0.0.1:1")
    loads: list[int] = []
    real = ssl.create_default_context

    def counted(*args: Any, **kwargs: Any) -> ssl.SSLContext:
        loads.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(ssl, "create_default_context", counted)
    internal_tls.cache_clear()
    for _ in range(3):
        await enrichment.bulk_enrich_iocs([{"value": "203.0.113.1", "ioc_type": "ip"}], tenant_id="t")
        await enrichment.enrich_ioc("203.0.113.1", "ip", tenant_id="t")
    assert len(loads) == 1


def test_the_shared_trust_store_still_verifies() -> None:
    context = internal_tls()
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
