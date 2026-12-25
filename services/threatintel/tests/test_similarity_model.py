"""Similarity search with a model, without one, and after the model changes.

Against Qdrant's own in-memory engine, so filters and vectors behave as they do
in the service.
"""

from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from app.storage import embedding
from app.storage.qdrant import IOC_COLLECTION, MODEL_KEY, QdrantStore
from qdrant_client import AsyncQdrantClient

VPN = {"type": "cve", "value": "CVE-1", "description": "vpn appliance"}
MAIL = {"type": "cve", "value": "CVE-2", "description": "mail server"}


class _Model:
    """One dimension per word it knows. Enough to tell two texts apart."""

    words = ("vpn", "mail", "cve")

    def embed(self, texts: list[str], **_kwargs: object) -> list[list[float]]:
        return [[float(w in t.lower()) for w in self.words] + [0.01] * 381 for t in texts]


@pytest_asyncio.fixture
async def store(monkeypatch) -> Any:
    monkeypatch.setattr(embedding, "_model", _Model())
    store = QdrantStore(AsyncQdrantClient(":memory:"))
    await store.initialize()
    yield store
    await store._client.close()


def _no_model(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(embedding, "_model", None)
    monkeypatch.setenv(embedding.PATH_VARIABLE, str(tmp_path / "absent"))


async def _payloads(store: QdrantStore) -> dict[str, dict[str, Any]]:
    points, _ = await store._client.scroll(IOC_COLLECTION, limit=10)
    return {p.payload["value"]: p.payload for p in points}


@pytest.mark.asyncio
async def test_a_search_finds_the_nearest_entry(store) -> None:
    await store.upsert_iocs([VPN, MAIL])
    found = await store.semantic_search("which vpn is exploited", limit=1, tenant_id="t")
    assert [f["value"] for f in found] == ["CVE-1"]
    assert store.embedding_ready is True


@pytest.mark.asyncio
async def test_without_a_model_the_indicator_is_kept_and_the_loss_is_said(store, monkeypatch, tmp_path) -> None:
    """It used to store zeros and report nothing, so an offline site had a search that could not work."""
    _no_model(monkeypatch, tmp_path)
    await store.upsert_iocs([VPN])
    assert MODEL_KEY not in (await _payloads(store))["CVE-1"]
    assert store.embedding_ready is False
    with pytest.raises(embedding.ModelUnavailable, match="python -m app.storage.embedding"):
        await store.semantic_search("vpn", tenant_id="t")


@pytest.mark.asyncio
async def test_entries_from_another_model_are_left_out_until_rebuilt(store, monkeypatch, tmp_path) -> None:
    _no_model(monkeypatch, tmp_path)
    await store.upsert_iocs([VPN])
    monkeypatch.setattr(embedding, "_model", _Model())
    await store.upsert_iocs([MAIL])
    assert [f["value"] for f in await store.semantic_search("vpn", tenant_id="t")] == ["CVE-2"]

    assert await store.reembed_stale() == 1
    assert (await store.semantic_search("vpn", limit=1, tenant_id="t"))[0]["value"] == "CVE-1"
    assert await store.reembed_stale() == 0, "a second start must have nothing left to do"


@pytest.mark.asyncio
async def test_a_search_never_crosses_tenants(store) -> None:
    await store.upsert_iocs([VPN], tenant_id="a")
    await store.upsert_iocs([MAIL], tenant_id="b")
    assert [f["value"] for f in await store.semantic_search("mail", tenant_id="a")] == ["CVE-1"]


def test_a_file_that_is_not_the_pinned_one_is_refused(monkeypatch, tmp_path) -> None:
    import io  # noqa: PLC0415

    monkeypatch.setattr(embedding.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(b"something else"))
    with pytest.raises(SystemExit, match="expected sha256"):
        embedding.fetch(tmp_path)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
