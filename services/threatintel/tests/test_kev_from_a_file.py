"""A site without internet reads the CISA catalogue from a file."""

from __future__ import annotations

import json

import pytest
from app import main
from app.clients.cisa_kev import kev_client_from_settings
from app.config import Settings


@pytest.mark.asyncio
async def test_the_catalogue_is_read_from_disk(tmp_path) -> None:
    catalogue = tmp_path / "kev.json"
    catalogue.write_text(json.dumps({"vulnerabilities": [{"cveID": "CVE-2021-44228"}]}), encoding="utf-8")
    assert await kev_client_from_settings(f"file://{catalogue}").fetch() == [{"cveID": "CVE-2021-44228"}]
    assert await kev_client_from_settings(f"file://{tmp_path}/missing.json").fetch() == []


def test_air_gap_mode_allows_the_file_and_not_the_public_address(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "PRAHARI_AIRGAPPED", True)
    assert main._airgap_check_feed_url("cisa-kev", "file:///app/offline/kev.json")
    assert not main._airgap_check_feed_url("cisa-kev", "https://www.cisa.gov/kev.json")


def test_the_allow_list_is_comma_separated(monkeypatch) -> None:
    monkeypatch.setenv("PRAHARI_AIRGAP_ALLOWLIST", "misp.example.in, TAXII.example.in")
    assert Settings().PRAHARI_AIRGAP_ALLOWLIST == ["misp.example.in", "taxii.example.in"]
    monkeypatch.setenv("PRAHARI_AIRGAP_ALLOWLIST", "")
    assert Settings().PRAHARI_AIRGAP_ALLOWLIST == []
