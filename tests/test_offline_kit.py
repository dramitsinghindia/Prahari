"""The offline kit: what the builder packs, and that both installers agree.

A whole kit is gigabytes, so building and installing one is a manual check. These
cover the parts a change elsewhere could break without anyone noticing.
"""

from __future__ import annotations

import errno
import gzip
import io
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_offline_kit as kit  # noqa: E402
import resolve_port_conflicts  # noqa: E402

SH = (ROOT / "infra/offline/install.sh").read_text(encoding="utf-8")
PS1 = (ROOT / "infra/offline/install.ps1").read_text(encoding="utf-8")


def test_images_survive_parallel_compression(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(kit, "_CHUNK", 1000)
    data = bytes(range(256)) * 300
    kit.compress(io.BytesIO(data), tmp_path / "x.gz")
    assert gzip.decompress((tmp_path / "x.gz").read_bytes()) == data


@pytest.mark.parametrize(
    ("model", "path"),
    [
        ("gemma4:e4b-it-q4_K_M", "models/manifests/registry.ollama.ai/library/gemma4/e4b-it-q4_K_M"),
        ("someone/model", "models/manifests/registry.ollama.ai/someone/model/latest"),
    ],
)
def test_a_model_is_copied_with_every_file_it_names(model: str, path: str) -> None:
    assert kit.model_manifest(model) == path
    manifest = {"config": {"digest": "sha256:aa"}, "layers": [{"digest": "sha256:bb"}, {"digest": "sha256:aa"}]}
    assert kit.model_files(manifest) == ["models/blobs/sha256-aa", "models/blobs/sha256-bb"]


@pytest.mark.skipif(not shutil.which("sha256sum"), reason="needs coreutils")
def test_a_changed_file_is_noticed(tmp_path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.json").write_text("{}")
    (tmp_path / "b").write_text("b")
    kit.write_checksums(tmp_path)
    check = ["sha256sum", "-c", "--quiet", "SHA256SUMS"]
    assert subprocess.run(check, cwd=tmp_path, check=False).returncode == 0
    (tmp_path / "data" / "a.json").write_text("{ }")
    assert subprocess.run(check, cwd=tmp_path, check=False, capture_output=True).returncode != 0


def test_both_installers_write_the_same_settings_and_compose_reads_them() -> None:
    linux = set(re.findall(r"\bput ([A-Z_]+) ", SH))
    windows = set(re.findall(r"Set-Setting '([A-Z_]+)'", PS1))
    assert linux == windows
    assert {"PRAHARI_AIRGAPPED", "PRAHARI_PULL_POLICY", "CISA_KEV_URL"} <= linux
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    # COMPOSE_PROFILES is read by Compose itself.
    assert not [name for name in linux - {"COMPOSE_PROFILES"} if f"${{{name}" not in compose]


def test_nothing_in_the_stack_calls_home() -> None:
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    assert services["qdrant"]["environment"]["QDRANT__TELEMETRY_DISABLED"] == "true"
    assert services["ollama"]["environment"]["OLLAMA_NO_CLOUD"] == "true"
    assert services["litellm"]["environment"]["LITELLM_LOCAL_MODEL_COST_MAP"] == "${PRAHARI_AIRGAPPED:-false}"
    assert "ENV ORT_DISABLE_TELEMETRY=1" in (ROOT / "services/threatintel/Dockerfile").read_text(encoding="utf-8")


def test_reference_data_is_mounted_where_it_is_read() -> None:
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]
    for name in ("threatintel", "ingest-worker", "agents", "purple-team"):
        assert "./infra/offline-data:/app/offline:ro" in services[name]["volumes"], name
    for name in kit.DATA:
        assert f"/app/offline/{name}" in SH
        assert f"/app/offline/{name}" in PS1


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is for Linux")
def test_a_setting_is_replaced_or_added_and_the_rest_kept(tmp_path) -> None:
    put = SH[SH.index("put() {") : SH.index("compose() {")]
    (tmp_path / ".env").write_text("# A=0\nA=1\nB=x=y & \\1\nA=2\n")
    subprocess.run(["sh", "-euc", f"DIR='{tmp_path}'\n{put}\nput A 'v/1&2'\nput C file:///c"], check=True)
    assert (tmp_path / ".env").read_text() == "# A=0\nA=v/1&2\nB=x=y & \\1\nC=file:///c\n"


def test_a_host_without_ipv6_does_not_look_full(monkeypatch) -> None:
    class NoIPv6(socket.socket):
        def bind(self, address):
            if self.family == socket.AF_INET6:
                raise OSError(errno.EADDRNOTAVAIL, "Cannot assign requested address")
            return super().bind(address)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        held = probe.getsockname()[1]
        monkeypatch.setattr(resolve_port_conflicts.socket, "socket", NoIPv6)
        assert resolve_port_conflicts._listening(held)
    assert not resolve_port_conflicts._listening(held)
