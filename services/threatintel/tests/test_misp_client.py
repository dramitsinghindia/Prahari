"""Indicators come out of a MISP event as something that can be matched."""

from __future__ import annotations

from app.clients.misp import MispClient

EVENT = {
    "uuid": "e",
    "info": "campaign",
    "Attribute": [
        {"type": "ip-dst|port", "value": "203.0.113.9|443"},
        {"type": "domain|ip", "value": "bad.example.com|203.0.113.10"},
        {"type": "url", "value": "http://bad.example.com/a|b"},
    ],
    "Object": [
        {
            "name": "file",
            "Attribute": [
                {"type": "sha256", "value": "a" * 64, "to_ids": True, "Tag": [{"name": "tlp:amber"}]},
                {"type": "filename|md5", "value": "x.exe|" + "b" * 32},
            ],
        }
    ],
}


def test_objects_and_joined_values_are_read() -> None:
    iocs = MispClient("https://misp", "k").extract_iocs(EVENT)
    assert [(i["type"], i["value"]) for i in iocs] == [
        ("ip-dst", "203.0.113.9"),
        ("domain", "bad.example.com"),
        ("ip-dst", "203.0.113.10"),
        ("url", "http://bad.example.com/a|b"),
        ("sha256", "a" * 64),
        ("md5", "b" * 32),
    ]
    assert iocs[4]["to_ids"] is True
    assert iocs[4]["tlp"] == "amber"
