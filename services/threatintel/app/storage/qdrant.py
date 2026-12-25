"""
Qdrant vector storage for semantic threat intelligence search.

Prahari — open-source AI Security Operations Center (AGPL-3.0)
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointStruct,
    PointVectors,
    VectorParams,
)

from app.storage import embedding

logger = structlog.get_logger(__name__)

_IOC_COLLECTION = "threatintel_iocs"
_ACTOR_COLLECTION = "threatintel_actors"

#: Public aliases. The read route in ``app.api.indicators`` needs to name the
#: collection it scrolls, and importing a private name across modules is how
#: two spellings of the same string end up in the tree.
IOC_COLLECTION = _IOC_COLLECTION
ACTOR_COLLECTION = _ACTOR_COLLECTION
_EMBEDDING_DIM = 1536  # text-embedding-3-small / ada-002

# Sentinel tenant for globally-shared feed intel (STIX/TAXII/MISP), which is
# public and intentionally visible to every tenant. Tenant-submitted or private
# intel is stored under the owning tenant id and is never returned to others.
SHARED_TENANT = "shared"


def tenant_scope_filter(tenant_id: str | None, *, include_shared: bool = True) -> Filter | None:
    """Build the Qdrant payload filter that scopes a search to a tenant.

    - ``tenant_id=None`` -> no filter (privileged/global read; callers must gate).
    - ``tenant_id=X`` -> matches points owned by X, plus the shared feed intel
      when ``include_shared`` (the common analyst case).

    Every tenant-facing search path MUST pass a concrete ``tenant_id`` so a
    query as tenant A can never surface tenant B's private vectors.
    """
    if tenant_id is None:
        return None
    allowed = [tenant_id]
    if include_shared and tenant_id != SHARED_TENANT:
        allowed.append(SHARED_TENANT)
    return Filter(must=[FieldCondition(key="tenant_id", match=MatchAny(any=allowed))])


#: Which model made a point's vector. Vectors from two models cannot be compared,
#: so a search reads only the current one's, and `reembed_stale` finds the rest.
#: Absent on a point stored while the model was unavailable.
MODEL_KEY = "embedding_model"


def _embed_sync(texts: list[str]) -> list[list[float]]:
    """The blocking half, kept separate so it is obvious what runs in a thread."""
    embeddings = list(embedding.load().embed(texts, batch_size=embedding.BATCH_SIZE))
    result = []
    for emb in embeddings:
        vec = list(emb)
        # Pad/truncate to expected dimension
        if len(vec) < _EMBEDDING_DIM:
            vec = vec + [0.0] * (_EMBEDDING_DIM - len(vec))
        elif len(vec) > _EMBEDDING_DIM:
            vec = vec[:_EMBEDDING_DIM]
        result.append(vec)
    return result


class QdrantStore:
    """
    Async Qdrant writer/searcher for threat intel embeddings.

    Vectors come from the local model in ``app.storage.embedding``. An indicator
    is stored whether or not that model loads, because the console lists and
    looks up indicators without it; what is lost is similarity search, and
    ``embedding_ready`` says so.
    """

    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client
        #: None until the first attempt.
        self.embedding_ready: bool | None = None

    async def initialize(self) -> None:
        """Create the collections, then converge the schema.

        Creation is `if not exists`, which is correct for a first run and a
        no-op afterwards — so on its own it can never change the shape of a
        collection that already exists. Anything beyond creation (a payload
        index, a quantization setting, and eventually a re-embed when the
        embedding model changes) has to come from the migration runner.
        """
        existing = await self._client.get_collections()
        existing_names = {c.name for c in existing.collections}

        for col in (_IOC_COLLECTION, _ACTOR_COLLECTION):
            if col not in existing_names:
                await self._client.create_collection(
                    collection_name=col,
                    vectors_config=VectorParams(size=_EMBEDDING_DIM, distance=Distance.COSINE),
                )
                logger.info("Created Qdrant collection", collection=col)

        await self._run_migrations()

    async def _run_migrations(self) -> None:
        """Apply pending vector-store migrations.

        Non-strict, matching the graph and lake runners: threat-intel
        enrichment degrades rather than taking the service down, and a
        pending migration is logged at ``error`` so a degraded start is
        visible rather than assumed.
        """
        try:
            from app.db.vector_migrations import (  # noqa: PLC0415
                pending_ids,
                pending_rebuilds,
                run_migrations,
            )
        except ImportError:
            # The runner lives in services/api and is vendored into
            # deployments that need it. Its absence means no migrations to
            # apply, not a broken store.
            return

        rebuilds = await pending_rebuilds(self._client)
        if rebuilds:
            logger.warning(
                "vector migrations include a re-embed; this is measured in "
                "hours for a large tenant and the alias keeps the existing "
                "collection serving until it completes",
                migrations=rebuilds,
            )

        applied = await run_migrations(self._client, strict=False)
        pending = await pending_ids(self._client)

        if applied:
            logger.info("Qdrant migrations applied", migrations=applied)
        if pending:
            logger.error("Qdrant migrations still pending", migrations=pending)

    async def upsert_iocs(self, iocs: list[dict[str, Any]], *, tenant_id: str = SHARED_TENANT) -> None:
        """Embed and upsert IOC documents into Qdrant for semantic search.

        ``tenant_id`` defaults to :data:`SHARED_TENANT` (global feed intel). It
        is stamped into every payload and folded into the point id so the same
        IOC submitted by two tenants does not collide or overwrite.
        """
        if not iocs:
            return

        texts = [self._ioc_to_text(ioc) for ioc in iocs]
        vectors, stamp = await self._vectors(texts)

        points = [
            PointStruct(
                id=self._point_id(tenant_id, f"{ioc['type']}:{ioc['value']}"),
                vector=vectors[idx],
                payload={**ioc, "tenant_id": tenant_id, **stamp},
            )
            for idx, ioc in enumerate(iocs)
        ]

        await self._client.upsert(
            collection_name=_IOC_COLLECTION,
            points=points,
        )
        logger.debug("Qdrant IOCs upserted", count=len(points), tenant_id=tenant_id)

    async def upsert_actors(self, actors: list[dict[str, Any]], *, tenant_id: str = SHARED_TENANT) -> None:
        """Embed and upsert threat actor documents (tenant-scoped payload + id)."""
        if not actors:
            return

        texts = [self._actor_to_text(a) for a in actors]
        vectors, stamp = await self._vectors(texts)

        points = [
            PointStruct(
                id=self._point_id(tenant_id, actor.get("name", "")),
                vector=vectors[idx],
                payload={**actor, "tenant_id": tenant_id, **stamp},
            )
            for idx, actor in enumerate(actors)
        ]

        await self._client.upsert(
            collection_name=_ACTOR_COLLECTION,
            points=points,
        )

    async def semantic_search(
        self,
        query: str,
        collection: str = _IOC_COLLECTION,
        limit: int = 10,
        *,
        tenant_id: str | None = None,
        include_shared: bool = True,
    ) -> list[dict[str, Any]]:
        """Semantic similarity search over threat intel, scoped to a tenant.

        Tenant-facing callers MUST pass ``tenant_id`` so a search as tenant A
        can never surface tenant B's private vectors. ``tenant_id=None`` is a
        privileged/global read and callers are responsible for gating it.
        """
        vectors = await self._embed([query])  # raises when there is no model: no answer beats a random one
        scope = tenant_scope_filter(tenant_id, include_shared=include_shared)
        current = FieldCondition(key=MODEL_KEY, match=MatchValue(value=embedding.MODEL))
        results = await self._client.query_points(
            collection_name=collection,
            query=vectors[0],
            limit=limit,
            query_filter=Filter(must=[*(scope.must if scope else []), current]),
        )
        return [r.payload for r in results.points if r.payload]

    @staticmethod
    def _point_id(tenant_id: str, natural_key: str) -> int:
        """Stable, tenant-scoped 63-bit point id (no cross-tenant collisions)."""
        raw = f"{tenant_id}:{natural_key}".encode()
        return abs(int(hashlib.md5(raw, usedforsecurity=False).hexdigest(), 16)) % (2**63)

    # ─── Private helpers ──────────────────────────────────────────────────────

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        """Vectors for these texts. Raises when the model cannot be used.

        Off the event loop, and with the model loaded once.

        This was ``async def`` and awaited nothing: ``model.embed(texts)`` is
        synchronous ONNX inference, so it ran on the event loop and the
        service answered *nothing at all* for its duration — not a request,
        not a health probe. The weekly chaos ``qdrant`` leg measured the
        consequence twice in a row: threatintel's first CISA KEV poll embeds
        1,756 indicators about 25 s after boot, and a readiness read landing
        in that window got no status line and no body, which the grader
        correctly scored as "threatintel stopped serving" while the store it
        was grading was not the cause.

        `asyncio.timeout` cannot save a caller from this, which is the part
        worth remembering: `/health` caps its own Qdrant probe at 1.5 s, but
        a blocked loop cannot run the timer either, so every in-process
        deadline in the service is suspended at once.

        """
        try:
            vectors = await asyncio.to_thread(_embed_sync, texts)
        except Exception as exc:
            if self.embedding_ready is not False:
                logger.error("Threat-intel similarity search is unavailable", error=str(exc))
            self.embedding_ready = False
            raise
        self.embedding_ready = True
        return vectors

    async def _vectors(self, texts: list[str]) -> tuple[list[list[float]], dict[str, str]]:
        """Vectors to store and the stamp that says which model made them.

        Without a model the vector is a placeholder and the stamp is missing, so
        nothing can match it and `reembed_stale` will come back for it.
        """
        try:
            return await self._embed(texts), {MODEL_KEY: embedding.MODEL}
        except Exception:
            return [[0.0] * _EMBEDDING_DIM for _ in texts], {}

    async def reembed_stale(self, *, batch: int = 128) -> int:
        """Give every point a vector from the current model. Returns how many changed.

        Covers a changed model and anything stored while there was none. Stops
        at the first failure: the next start tries again.
        """
        stale = Filter(must_not=[FieldCondition(key=MODEL_KEY, match=MatchValue(value=embedding.MODEL))])
        done = 0
        for collection, to_text in ((_IOC_COLLECTION, self._ioc_to_text), (_ACTOR_COLLECTION, self._actor_to_text)):
            while True:
                points, _ = await self._client.scroll(collection, scroll_filter=stale, limit=batch, with_payload=True, with_vectors=False)
                if not points:
                    break
                vectors = await self._embed([to_text(p.payload or {}) for p in points])
                await self._client.update_vectors(
                    collection, points=[PointVectors(id=p.id, vector=v) for p, v in zip(points, vectors, strict=True)]
                )
                await self._client.set_payload(collection, payload={MODEL_KEY: embedding.MODEL}, points=[p.id for p in points])
                done += len(points)
        if done:
            logger.info("Threat-intel vectors rebuilt", points=done, model=embedding.MODEL)
        return done

    @staticmethod
    def _actor_to_text(actor: dict[str, Any]) -> str:
        return f"{actor.get('name', '')} {actor.get('description', '')}"

    @staticmethod
    def _ioc_to_text(ioc: dict[str, Any]) -> str:
        parts = [
            ioc.get("type", ""),
            ioc.get("value", ""),
            ioc.get("description", ""),
            " ".join(ioc.get("tags", [])),
        ]
        return " ".join(p for p in parts if p)
