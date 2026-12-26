"""Repeated failed sign-ins on a firewall or its VPN raise an alert.

Ingest writes these events: `services/ingest/internal/normalizer/templates/firewall.yaml`
supplies the field names, read here from the template so the two cannot drift.
"""

from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from app.services.windowed_detection import WindowedDetectionEngine

from tests.redis_doubles import FakeRedis

TEMPLATE = Path(__file__).resolve().parents[2] / "ingest/internal/normalizer/templates/firewall.yaml"


def _failure(tenant: str, n: int, user: str) -> dict:
    slots = yaml.safe_load(TEMPLATE.read_text())["field_map"]
    values = {"login_event": "authentication", "login_outcome": "failure", "login_user": user, "login_src_ip": "203.0.113.9"}
    line = f"<166>fw1 %ASA-6-113005: AAA user authentication Rejected : user = {user} : user IP = 203.0.113.9"
    return {
        "id": f"fw-{n}",
        "tenant_id": tenant,
        "ocsf_event": {"class_uid": 3002, "raw_data": line, **{slots[k]: v for k, v in values.items()}},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("user", "attempts", "rule"),
    [("asha", 5, "wd-bruteforce-auth"), ("user{n}", 10, "wd-password-spray")],
)
async def test_failed_firewall_sign_ins_are_counted(user, attempts, rule):
    engine, tenant = WindowedDetectionEngine(FakeRedis()), str(uuid4())
    fired = []
    for n in range(attempts):
        event = _failure(tenant, n, user.format(n=n))
        fired.append([hit for hit in await engine.evaluate(event) if hit.rule_id == rule])
    assert not any(fired[:-1])
    alert = engine.build_alert(event, fired[-1][0])
    assert alert.src_ip == "203.0.113.9"
    assert alert.severity.value == "high"
