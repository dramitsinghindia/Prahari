"""The address that was checked is the address that is connected to.

A hostname used to be resolved twice: once by the guard, which judged the
answer, and again by the HTTP client. These drive a real listener over a real
socket, with a resolver that changes its answer between lookups the way a
hostile domain's does.
"""

from __future__ import annotations

import datetime
import socket
import ssl
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx
import pytest
from app.hunt.from_report import ReportFetchError, fetch_report
from app.playbook import ssrf_guard
from app.playbook.engine import PlaybookStep, StepType, _handle_http_outbound
from app.playbook.ssrf_guard import pinned_transport

PUBLIC = "93.184.216.34"
HOST = "report.example.com"


class _Server(HTTPServer):
    hosts: list[str]


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler's spelling
        self.server.hosts.append(self.headers["Host"])  # type: ignore[attr-defined]
        self.send_response(200)
        self.send_header("Content-Length", "15")
        self.end_headers()
        self.wfile.write(b"internal secret")

    def log_message(self, *args: Any) -> None:
        return


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)


@pytest.fixture
def server() -> Iterator[_Server]:
    srv = _Server(("127.0.0.1", 0), _Handler)
    srv.hosts = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _resolver(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[str]:
    """Answer lookups of HOST in turn, repeating the last; leave others alone."""
    real = socket.getaddrinfo
    asked: list[str] = []

    def fake(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        name = host.decode() if isinstance(host, bytes) else host
        if name != HOST:
            return real(host, port, *args, **kwargs)
        answer = answers[min(len(asked), len(answers) - 1)]
        asked.append(answer)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (answer, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    return asked


async def test_a_report_host_that_rebinds_to_loopback_is_not_reached(server: _Server, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _resolver(monkeypatch, PUBLIC, "127.0.0.1")
    with pytest.raises(ReportFetchError, match="destination refused"):
        await fetch_report(f"http://{HOST}:{server.server_port}/", enabled=True, timeout=5)
    assert asked == [PUBLIC, "127.0.0.1"], "the second lookup is what the guard has to judge"
    assert server.hosts == []


async def test_a_playbook_step_host_that_rebinds_is_not_reached(server: _Server, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRAHARI_PLAYBOOK_HTTP_EXECUTE", "1")
    _resolver(monkeypatch, PUBLIC, "127.0.0.1")
    step = PlaybookStep(id="s", name="s", type=StepType.HTTP, params={"url": f"http://{HOST}:{server.server_port}/", "method": "GET"})
    async with httpx.AsyncClient() as engine_client:
        with pytest.raises(httpx.ConnectError, match="destination refused"):
            await _handle_http_outbound(step, {}, engine_client)
    assert server.hosts == []


async def test_an_approved_address_is_reached_under_its_own_name(server: _Server, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssrf_guard, "_is_disallowed_address", lambda ip, *, allow_private: (False, ""))
    asked = _resolver(monkeypatch, "127.0.0.1", PUBLIC)
    async with httpx.AsyncClient(transport=pinned_transport()) as client:
        response = await client.get(f"http://{HOST}:{server.server_port}/")
    assert response.text == "internal secret"
    assert asked == ["127.0.0.1"], "one lookup, and the connection used its answer"
    assert server.hosts == [f"{HOST}:{server.server_port}"]
    assert response.request.url.host == HOST


async def test_the_next_approved_address_is_tried_when_one_does_not_answer(server: _Server, monkeypatch: pytest.MonkeyPatch) -> None:
    import ipaddress

    dead, live = ipaddress.ip_address("127.0.0.2"), ipaddress.ip_address("127.0.0.1")
    monkeypatch.setattr(ssrf_guard, "_approved_addresses", lambda host, *, allow_private: [dead, live])
    async with httpx.AsyncClient(transport=pinned_transport()) as client:
        assert (await client.get(f"http://{HOST}:{server.server_port}/")).status_code == 200


def test_a_configured_proxy_is_left_in_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    """The proxy resolves the name; a transport here would bypass the proxy."""
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:3128")
    assert pinned_transport() is None


def _certificate(name: str, directory: Any) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    path = directory / f"{name}.pem"
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    return str(path)


@pytest.mark.parametrize(("certified", "accepted"), [(HOST, True), ("other.example.com", False)])
async def test_the_certificate_is_verified_against_the_hostname(
    certified: str, accepted: bool, server: _Server, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """Connecting by address must not turn into verifying by address, or not at all."""
    pem = _certificate(certified, tmp_path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(pem)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    monkeypatch.setenv("SSL_CERT_FILE", pem)
    monkeypatch.setattr(ssrf_guard, "_is_disallowed_address", lambda ip, *, allow_private: (False, ""))
    _resolver(monkeypatch, "127.0.0.1")
    async with httpx.AsyncClient(transport=pinned_transport()) as client:
        if accepted:
            assert (await client.get(f"https://{HOST}:{server.server_port}/")).status_code == 200
        else:
            with pytest.raises(httpx.ConnectError, match="[Hh]ostname mismatch"):
                await client.get(f"https://{HOST}:{server.server_port}/")
