"""The Indian checklists: their text holds together, and their proofs are true.

The proofs run through HTTP and a migrated PostgreSQL, because each is a claim an
auditor reads: a late report must say late, a window that is too short must not
pass, and one organisation's records must never prove another's duty.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from app.api.v1.deps import CurrentUser, get_current_user
from app.api.v1.endpoints.compliance_framework import resolve_framework, router
from app.db.clickhouse import LakeQueryResult
from app.db.database import get_db
from app.services import compliance_india
from app.services.regulatory_clocks import RULES
from fastapi import FastAPI
from live_rls import bind_tenant
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

INDIA = compliance_india.BY_ID


# ── the text ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("slug", ["cert_in", "rbi", "sebi_cscrf", "dpdp"])
def test_the_console_reaches_each_checklist(slug: str) -> None:
    assert resolve_framework(slug) in INDIA


def test_every_duty_says_what_where_and_who() -> None:
    for framework, duties in INDIA.items():
        for duty in duties.values():
            where = f"{framework} {duty.id}"
            assert duty.asks and duty.how and duty.reference, where
            assert duty.support in ("evidence", "partly", "yours"), where
            # Claiming a record needs a way to read it; disclaiming a duty rules one out.
            assert duty.support != "evidence" or duty.proof, where
            assert duty.support != "yours" or duty.proof is None, where


def test_the_guide_lists_the_same_duties() -> None:
    guide = (Path(__file__).resolve().parents[3] / "apps/docs/docs/concepts/compliance-checklists.md").read_text(encoding="utf-8")
    for duties in INDIA.values():
        for duty in duties.values():
            assert f"| {duty.title} | {duty.reference} |" in guide, duty.id


def test_the_reporting_clocks_named_exist() -> None:
    assert {"cert_in", "rbi_cyber_incident", "sebi_cscrf", "sebi_cscrf_portal", "dpdp_board"} <= set(RULES)
    hours = {"cert_in": 6, "rbi_cyber_incident": 6, "sebi_cscrf": 6, "sebi_cscrf_portal": 24, "dpdp_board": 72}
    assert {key: RULES[key].hours for key in hours} == hours


# ── the proofs ─────────────────────────────────────────────────────────────


class Api:
    def __init__(self, client: httpx.AsyncClient, db: AsyncSession, tenant: uuid.UUID, other: uuid.UUID) -> None:
        self.client, self.db, self.tenant, self.other = client, db, tenant, other

    async def run(self, sql: str, tenant: uuid.UUID | None = None, **params: Any) -> None:
        await bind_tenant(self.db, tenant or self.tenant)
        await self.db.execute(text(sql), {"t": tenant or self.tenant, **params})
        await self.db.commit()

    async def results(self, framework: str) -> dict[str, dict[str, str]]:
        response = await self.client.post(f"/api/v1/compliance/{framework}/collect")
        assert response.status_code == 201, response.text
        return {r["control_id"]: r for r in response.json()["results"]}

    async def file_report(self, regime: str, *, hours_taken: float, tenant: uuid.UUID | None = None) -> None:
        case, start = uuid.uuid4(), datetime.now(UTC) - timedelta(days=2)
        await self.run("INSERT INTO prahari_cases (id, tenant_id, title) VALUES (:c, :t, 'Incident')", tenant, c=case)
        await self.run(
            "INSERT INTO case_regulatory_clocks (tenant_id, case_id, regime, started_at, due_at, status, filed_at)"
            " VALUES (:t, :c, :r, :s, :d, 'filed', :f)",
            tenant,
            c=case,
            r=regime,
            s=start,
            d=start + timedelta(hours=RULES[regime].hours),
            f=start + timedelta(hours=hours_taken),
        )


@pytest_asyncio.fixture
async def api() -> AsyncIterator[Api]:
    dsn = os.environ.get("DATABASE_URL", "")
    required = os.environ.get("MSSP_ISOLATION_REQUIRED", "").strip() not in ("", "0", "false")
    if "postgres" not in dsn:
        (pytest.fail if required else pytest.skip)("requires PostgreSQL with the API migration chain")
    engine = create_async_engine(dsn)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    tenant, other = uuid.uuid4(), uuid.uuid4()
    try:
        async with factory() as db:
            for each in (tenant, other):
                await db.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:id, 'India', :s)"), {"id": each, "s": str(each)})
            await db.commit()
            app = FastAPI()
            app.include_router(router, prefix="/api/v1")
            app.dependency_overrides[get_current_user] = lambda: CurrentUser(
                user_id=uuid.uuid4(),
                tenant_id=tenant,
                role="admin",
                email="a@example.test",
                resolved_permissions=frozenset({"reports:read", "reports:write"}),
            )

            async def session() -> AsyncIterator[AsyncSession]:
                async with factory() as request_db:
                    await bind_tenant(request_db, tenant)
                    yield request_db

            app.dependency_overrides[get_db] = session
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://api.test") as client:
                yield Api(client, db, tenant, other)
    finally:
        await engine.dispose()


@pytest.mark.parametrize("framework", ["cert_in", "rbi", "sebi_cscrf", "dpdp"])
async def test_an_empty_organisation_proves_nothing(api: Api, framework: str) -> None:
    results = await api.results(framework)
    assert [r for r in results.values() if r["outcome"] == "collected"] == []
    assert not [r for r in results.values() if "API log" in r["detail"]], "a proof could not be read at all"


async def test_reports_say_when_they_were_late_and_whose_they_are(api: Api) -> None:
    await api.file_report("cert_in", hours_taken=3)
    await api.file_report("cert_in", hours_taken=9)
    await api.file_report("rbi_cyber_incident", hours_taken=1, tenant=api.other)
    cert_in = (await api.results("cert_in"))["Para-ii"]
    assert cert_in["outcome"] == "collected"
    assert "2 filed, 1 of them late" in cert_in["detail"]
    assert (await api.results("rbi"))["Para-182"]["outcome"] == "manual", "another organisation's report counted"


async def test_logs_are_kept_only_when_the_store_holds_them(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    async def lake(*_: Any, **__: Any) -> LakeQueryResult:
        return LakeQueryResult(columns=["count()", "min"], rows=[held], row_count=1, elapsed_ms=1)

    held: list[Any] = [5000, datetime(2026, 5, 1, tzinfo=UTC)]
    monkeypatch.setattr(compliance_india, "execute_lake_query", lake)
    short = (await api.results("cert_in"))["Para-iv-keep"]
    assert short["outcome"] == "manual" and "raw events for 90" in short["detail"]

    await api.run("INSERT INTO retention_policies (tenant_id, raw_events_days, alerts_days, audit_days) VALUES (:t, 180, 365, 730)")
    kept = (await api.results("cert_in"))["Para-iv-keep"]
    assert kept["outcome"] == "collected" and "oldest from 2026-05-01" in kept["detail"], kept
    # Six months satisfies CERT-In and not the one year of the DPDP rules.
    assert (await api.results("dpdp"))["Rule-6-1-e"]["outcome"] == "manual"

    held[:] = [0, datetime(1970, 1, 1, tzinfo=UTC)]
    empty = (await api.results("cert_in"))["Para-iv-keep"]
    assert empty["outcome"] == "manual" and "holds no logs" in empty["detail"]


async def test_silent_sources_and_untouched_alerts_are_named(api: Api) -> None:
    source = (
        "INSERT INTO connectors (id, tenant_id, name, connector_type, category, is_enabled, auth_config, connector_config, last_event_at)"
        " VALUES (:i, :t, :n, 'x', 'siem', true, '{}', '{}', :at)"
    )
    await api.run(source, i=uuid.uuid4(), n="Core firewall", at=datetime.now(UTC))
    await api.run(source, i=uuid.uuid4(), n="Mail gateway", at=datetime.now(UTC) - timedelta(days=9))
    alert = "INSERT INTO alerts (id, tenant_id, title, severity, status) VALUES (:i, :t, 'a', :v, :s)"
    await api.run(alert, i=uuid.uuid4(), v="critical", s="new")
    await api.run(alert, i=uuid.uuid4(), v="low", s="resolved")
    rbi = await api.results("rbi")
    assert "1 of 2 enabled log sources" in rbi["Para-143-215"]["detail"]
    assert "Nothing arrived from: Mail gateway" in rbi["Para-143-215"]["detail"]
    assert "2 alerts" in rbi["Para-96"]["detail"] and "Not looked at yet: 1, 1 of those high or critical" in rbi["Para-96"]["detail"]


async def test_the_page_carries_the_source_and_the_guidance(api: Api) -> None:
    body = (await api.client.get("/api/v1/compliance/dpdp")).json()
    assert body["source"]["url"].startswith("https://www.meity.gov.in/") and "May 2027" in body["source"]["scope"]
    duty = next(c["control"] for c in body["controls"] if c["control"]["control_id"] == "Rule-7-2-b")
    assert duty["reference"] == "Rule 7(2)(b)" and duty["support"] == "evidence" and duty["how"]
    assert (await api.client.get("/api/v1/compliance/soc2")).json()["source"] is None
