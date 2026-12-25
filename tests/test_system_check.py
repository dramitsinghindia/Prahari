"""The system check probes what exists and does not pass what is broken."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("run_system_check", REPO / "tests/e2e/system_check/run_system_check.py")
assert _spec and _spec.loader
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

ALERT = "f4063e68-177b-512c-8638-fccf03e361ff"


def test_every_read_is_a_published_route_that_needs_no_parameter() -> None:
    paths = yaml.safe_load((REPO / "docs/openapi.yaml").read_text(encoding="utf-8"))["paths"]
    for read in check.READS:
        assert not [p["name"] for p in paths[read]["get"].get("parameters", []) if p.get("required")], read


def test_every_probed_port_is_one_compose_publishes() -> None:
    services = yaml.safe_load((REPO / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    for name, port, _ in check.SERVICES:
        assert any(str(p).endswith(f":{port}") for p in services[name]["ports"]), name


def test_the_log_line_it_reads_is_the_one_the_worker_writes() -> None:
    worker = (REPO / "services/agents/app/workers/fused_alert_consumer.py").read_text(encoding="utf-8")
    assert re.search(r'"auto_triage_worker\.reflex_timings",\s+run_id=.*\s+alert_id=.*\s+tier=tier', worker)


@pytest.mark.parametrize(
    "line",
    [
        f"agents-1 | \x1b[1mauto_triage_worker.reflex_timings\x1b[0m alert_id={ALERT} tier=llm",
        "agents-1 | " + json.dumps({"event": "auto_triage_worker.reflex_timings", "alert_id": ALERT, "tier": "llm"}),
    ],
)
def test_the_tier_is_read_from_either_log_format_and_only_for_that_alert(line: str) -> None:
    other = line.replace(ALERT, "0" * 8 + ALERT[8:]).replace("llm", "deterministic")
    assert check.triage_tier(f"{line}\n{other}", ALERT) == "llm"
    assert check.triage_tier(other, ALERT) is None


@pytest.mark.parametrize(
    ("row", "fine"),
    [
        ({"State": "running", "Health": "healthy"}, True),
        ({"State": "running", "Health": ""}, True),
        ({"State": "exited", "ExitCode": 0}, True),
        ({"State": "running", "Health": "unhealthy"}, False),
        ({"State": "exited", "ExitCode": 1}, False),
        ({"State": "restarting", "ExitCode": 1}, False),
        ({"State": "created", "ExitCode": 0}, False),
    ],
)
def test_a_broken_container_is_reported(row: dict, fine: bool) -> None:
    assert (check.container_problem(row) is None) is fine


def test_both_shapes_of_compose_output_are_read() -> None:
    rows = [{"Service": "api"}, {"Service": "web"}]
    assert check.parse_containers(json.dumps(rows)) == rows
    assert check.parse_containers("\n".join(map(json.dumps, rows))) == rows
