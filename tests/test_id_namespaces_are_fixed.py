"""The seeds behind derived ids must keep the values already in databases.

They were computed from the original project's web address. The address is gone
from the code and the results are written out instead. A different value would
make every alert already triaged, and every event already stored, look new.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

SEEDS = [
    ("services/agents/app/orchestrator/router.py", "_PRAHARI_ROUTER_NAMESPACE", "e1c132ee-97ef-553d-8330-99518f0ca6b6"),
    ("services/agents/app/workers/fused_alert_consumer.py", "_NAMESPACE", "e87230f9-81b5-5438-9aef-8a372902bc9b"),
    ("services/fusion/app/services/lake_writer.py", "_EVENT_ID_NAMESPACE", "486b9f65-e186-5f91-96f1-0ee1f82de1ae"),
    ("services/api/app/services/incident_timeline.py", "_EVENT_ID_NAMESPACE", "486b9f65-e186-5f91-96f1-0ee1f82de1ae"),
]


@pytest.mark.parametrize(("path", "name", "value"), SEEDS)
def test_the_seed_has_not_changed(path: str, name: str, value: str) -> None:
    source = (REPO / path).read_text(encoding="utf-8")
    assert re.findall(rf"^{name} = (.+)$", source, re.M) == [f'uuid.UUID("{value}")']
