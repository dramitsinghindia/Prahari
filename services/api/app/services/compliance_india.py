"""Indian security and privacy rules, as a checklist an auditor can follow.

The duties are in ``app/data/compliance_india.yaml``, each in plain words with the
paragraph it comes from. This module reads them and holds the proofs.

What this is not
----------------
It is not the whole of any rule book. The entries are the duties a security
operations centre touches, plus the neighbouring ones a reader would otherwise
assume Prahari covers. Those say plainly that they are the organisation's own.
Nor is it advice on whether a rule applies: SEBI's framework alone has five classes
of entity with different duties.

How Prahari stands to each duty (``support``)
--------------------------------------------
* ``evidence``: Prahari can show its own records for this duty.
* ``partly``: Prahari does part of it, and the rest needs the organisation's proof.
* ``yours``: outside Prahari.

``evidence`` never means "met". A collected item waits for an administrator to
accept it, and each proof below states what it found, late reports included.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final, Literal

import yaml
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.clickhouse import execute_lake_query
from app.services.retention import resolve_policy

Support = Literal["evidence", "partly", "yours"]
#: (there is something to show, what was found, the figures)
Proof = tuple[bool, str, dict[str, Any]]
logger = logging.getLogger(__name__)

Attestation = Callable[[AsyncSession, uuid.UUID], Awaitable[Proof]]

#: How far back "recently" reaches: one quarter, the shortest review period the
#: SEBI framework sets for monitoring and hunting.
_QUARTER: Final = 92


# ── Proofs, each read from this tenant's own records ───────────────────────


async def _sources_reporting(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    """Which log sources delivered something in the last day."""
    rows = (
        await db.execute(
            text(
                "SELECT name, connector_type, category, last_event_at > now() - interval '1 day' AS fresh"
                "  FROM connectors WHERE tenant_id = :t AND is_enabled ORDER BY name"
            ),
            {"t": tenant_id},
        )
    ).fetchall()
    fresh = [r.name for r in rows if r.fresh]
    silent = [r.name for r in rows if not r.fresh]
    if not fresh:
        return False, f"None of the {len(rows)} enabled connectors delivered an event in the last day.", {}
    found = f"{len(fresh)} of {len(rows)} enabled log sources delivered events in the last day: {', '.join(fresh[:12])}"
    found += ", and others." if len(fresh) > 12 else "."
    if silent:
        found += f" Nothing arrived from: {', '.join(silent[:12])}."
    return True, found, {"reporting": fresh, "silent": silent}


async def _alerts_handled(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    """How many alerts of the last quarter somebody or something looked at."""
    row = (
        await db.execute(
            text(
                "SELECT count(*) AS total,"
                "       count(*) FILTER (WHERE status = 'new' AND disposition IS NULL) AS untouched,"
                "       count(*) FILTER (WHERE status = 'new' AND disposition IS NULL"
                "                          AND severity IN ('high', 'critical')) AS untouched_high,"
                "       count(*) FILTER (WHERE disposition_source = 'analyst') AS by_analyst"
                "  FROM alerts WHERE tenant_id = :t AND created_at > now() - make_interval(days => :d)"
            ),
            {"t": tenant_id, "d": _QUARTER},
        )
    ).one()
    figures = {key: int(getattr(row, key)) for key in ("total", "untouched", "untouched_high", "by_analyst")}
    if not figures["total"]:
        return False, f"No alerts were raised in the last {_QUARTER} days, so there is nothing to show.", {}
    return (
        True,
        f"{figures['total']} alerts in the last {_QUARTER} days: {figures['total'] - figures['untouched']} looked at, "
        f"{figures['by_analyst']} of them judged by an analyst. Not looked at yet: {figures['untouched']}, "
        f"{figures['untouched_high']} of those high or critical.",
        {**figures, "days": _QUARTER},
    )


def _reports_filed(*regimes: str) -> Attestation:
    async def attest(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
        row = (
            await db.execute(
                text(
                    "SELECT count(*) FILTER (WHERE status = 'filed') AS filed,"
                    "       count(*) FILTER (WHERE status = 'filed' AND filed_at > due_at) AS late,"
                    "       count(*) FILTER (WHERE status = 'open' AND due_at < now()) AS overdue,"
                    "       count(*) FILTER (WHERE status = 'not_required') AS not_required"
                    "  FROM case_regulatory_clocks"
                    " WHERE tenant_id = :t AND regime = ANY(:r) AND created_at > now() - interval '1 year'"
                ),
                {"t": tenant_id, "r": list(regimes)},
            )
        ).one()
        figures = {key: int(getattr(row, key)) for key in ("filed", "late", "overdue", "not_required")}
        if not figures["filed"] and not figures["overdue"]:
            return False, "No report was filed from a case in the last year. If no incident needed one, say so here yourself.", figures
        return (
            True,
            f"In the last year: {figures['filed']} filed, {figures['late']} of them late; {figures['overdue']} past due and not filed; "
            f"{figures['not_required']} recorded as not required.",
            figures,
        )

    return attest


def _logs_kept(days: int) -> Attestation:
    async def attest(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
        """The window is a setting; the oldest row is the fact. Both are stated."""
        row = (
            await db.execute(
                text("SELECT raw_events_days, alerts_days, audit_days FROM retention_policies WHERE tenant_id = :t"), {"t": tenant_id}
            )
        ).first()
        policy = resolve_policy(dict(row._mapping) if row else None)
        kept = policy.as_dict()
        short = [f"{name.removesuffix('_days').replace('_', ' ')} for {value}" for name, value in kept.items() if value < days]
        if short:
            return (
                False,
                f"Prahari is set to keep {' and '.join(short)} days, under the {days} needed. Change it in Settings, Retention.",
                kept,
            )
        try:
            result = await execute_lake_query(
                "SELECT count(), min(event_time) FROM prahari.raw_events WHERE tenant_id = %(tenant_id)s",
                params={"tenant_id": str(tenant_id)},
            )
            count, oldest = int(result.rows[0][0]), result.rows[0][1]
        except Exception:  # noqa: BLE001 - an unreachable store is unknown, not empty
            logger.warning("compliance: the event lake could not be read", exc_info=True)
            return (
                False,
                "The retention windows are long enough, but the event lake did not answer. Without it Prahari keeps "
                "alerts and not the raw logs. It runs in the full profile.",
                kept,
            )
        if not count:
            return False, "The retention windows are long enough, but the event lake holds no logs yet.", kept
        return (
            True,
            f"Raw logs are kept {policy.raw_events_days} days, alerts {policy.alerts_days} and the audit trail {policy.audit_days}. "
            f"{count} raw log records are held, the oldest from {str(oldest)[:10]}.",
            {**kept, "records": count, "oldest": str(oldest)},
        )

    return attest


async def _root_causes(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    row = (
        await db.execute(
            text(
                "SELECT count(*) FILTER (WHERE status = 'determined') AS determined,"
                "       count(*) FILTER (WHERE status = 'hypothesis') AS hypothesis,"
                "       count(*) FILTER (WHERE status = 'undetermined') AS undetermined"
                "  FROM case_root_cause_records WHERE tenant_id = :t AND created_at > now() - interval '1 year'"
            ),
            {"t": tenant_id},
        )
    ).one()
    figures = {key: int(getattr(row, key)) for key in ("determined", "hypothesis", "undetermined")}
    if not sum(figures.values()):
        return False, "No case has a root cause recorded in the last year.", figures
    return (
        True,
        f"Root cause recorded on {sum(figures.values())} cases in the last year: {figures['determined']} determined, "
        f"{figures['hypothesis']} still a hypothesis, {figures['undetermined']} could not be determined.",
        figures,
    )


async def _hunts_run(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    row = (
        await db.execute(
            text(
                "SELECT count(*) AS runs, count(DISTINCT r.hunt_id) AS hunts, max(r.run_at) AS latest"
                "  FROM prahari_hunt_runs r JOIN prahari_hunts h ON h.id = r.hunt_id"
                " WHERE h.tenant_id = :t AND r.error IS NULL AND r.run_at > now() - make_interval(days => :d)"
            ),
            {"t": tenant_id, "d": _QUARTER},
        )
    ).one()
    if not row.runs:
        return False, f"No threat hunt completed in the last {_QUARTER} days.", {}
    return (
        True,
        f"{row.runs} completed runs of {row.hunts} threat hunts in the last {_QUARTER} days, the latest on {row.latest:%d %B %Y}.",
        {"runs": int(row.runs), "hunts": int(row.hunts), "latest": row.latest.isoformat()},
    )


async def _audit_trail(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    """The audit chain, replayed. Imported here because routes import services."""
    from app.api.v1.endpoints.health import get_audit_chain_health

    chain = await get_audit_chain_health(user=SimpleNamespace(tenant_id=tenant_id), db=db)  # type: ignore[arg-type]
    figures = {key: chain[key] for key in ("total_rows", "unchained_rows", "replay_window", "replay_intact", "tail_intact")}
    if not figures["total_rows"]:
        return False, "The audit trail is empty.", figures
    if chain["replay_breaks_since_serialized_writer"] or not figures["tail_intact"]:
        return (
            False,
            "The seal on the audit trail is broken: a record was changed or removed. Look into it before relying on the trail.",
            figures,
        )
    found = f"{figures['total_rows']} actions recorded in Prahari. "
    if figures["replay_intact"]:
        found += f"The seal on the latest {figures['replay_window']} was checked and is unbroken."
    else:
        found += "The only breaks in the seal are among the oldest, which an early version wrote differently."
    return True, found, figures


async def _second_factor(db: AsyncSession, tenant_id: uuid.UUID) -> Proof:
    row = (
        await db.execute(
            text(
                "SELECT count(*) AS users, count(*) FILTER (WHERE"
                "   EXISTS (SELECT 1 FROM prahari_user_mfa m WHERE m.user_id = u.id AND m.confirmed_at IS NOT NULL)"
                "   OR EXISTS (SELECT 1 FROM passkey_credentials p WHERE p.user_id = u.id AND p.revoked_at IS NULL)) AS protected"
                "  FROM users u WHERE u.tenant_id = :t AND u.is_active"
            ),
            {"t": tenant_id},
        )
    ).one()
    figures = {"users": int(row.users), "protected": int(row.protected)}
    if not figures["protected"]:
        return False, f"None of Prahari's own {figures['users']} active users has a second factor.", figures
    return (
        True,
        f"{figures['protected']} of Prahari's own {figures['users']} active users have an authenticator app or passkey. "
        "This says nothing about other systems.",
        figures,
    )


# ── The duties, from app/data/compliance_india.yaml ────────────────────────

_PROOFS: Final[dict[str, Attestation]] = {
    "sources_reporting": _sources_reporting,
    "alerts_handled": _alerts_handled,
    "root_causes": _root_causes,
    "hunts_run": _hunts_run,
    "audit_trail": _audit_trail,
    "second_factor": _second_factor,
}


@dataclass(frozen=True)
class Duty:
    id: str
    title: str
    #: What the rule asks for, in plain words. A summary, not a quotation.
    asks: str
    support: Support
    #: What Prahari does and where, or what the organisation has to show.
    how: str
    #: Where the rule says it.
    reference: str
    proof: Attestation | None = None


@dataclass(frozen=True)
class Source:
    name: str
    #: What a reader must know before using the list.
    scope: str
    url: str


def _proof(spec: Any) -> Attestation | None:
    if spec is None or isinstance(spec, str):
        return _PROOFS[spec] if spec else None
    [(kind, argument)] = spec.items()
    return {"reports_filed": lambda: _reports_filed(*argument), "logs_kept": lambda: _logs_kept(argument)}[kind]()


_DATA: Final = yaml.safe_load((Path(__file__).resolve().parent.parent / "data" / "compliance_india.yaml").read_text(encoding="utf-8"))

#: When the regulators' texts were last read.
CHECKED: Final[date] = _DATA.pop("checked")
SOURCES: Final[dict[str, Source]] = {key: Source(entry["name"], entry["scope"], entry["url"]) for key, entry in _DATA.items()}
BY_ID: Final[dict[str, dict[str, Duty]]] = {
    key: {duty["id"]: Duty(**{**duty, "proof": _proof(duty.get("proof"))}) for duty in entry["duties"]} for key, entry in _DATA.items()
}
#: What ``FRAMEWORKS`` holds for every framework: control id to title.
CONTROLS: Final[dict[str, dict[str, str]]] = {key: {duty.id: duty.title for duty in duties.values()} for key, duties in BY_ID.items()}
