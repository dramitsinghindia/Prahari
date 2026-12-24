"""Discarding one chat model must not freeze another connection.

A model that owns its HTTP client leaves a garbage cycle holding an idle
socket. The collector closes the socket, the client's finalizer then schedules
its own close, and that close tells the event loop to stop watching a file
descriptor number the process may already have handed to a new connection. The
new connection completes and its owner is never told.
"""

from __future__ import annotations

import asyncio
import gc
import json
import socket

import httpx
import pytest
from app.llm.factory import make_chat_model


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Answer every request on the connection, and keep it open."""
    body = json.dumps(
        {
            "id": "r",
            "object": "chat.completion",
            "created": 0,
            "model": "recorded-model",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
        }
    ).encode()
    try:
        while head := await reader.readuntil(b"\r\n\r\n"):
            length = next(int(line.split(b":")[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length"))
            await reader.readexactly(length)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        writer.close()


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("PRAHARI_MODEL_PIN_TRIAGE", "recorded-model")


async def _one_call(port: int) -> None:
    model = make_chat_model("triage", base_url=f"http://127.0.0.1:{port}/v1", api_key="k")
    assert (await model.ainvoke("hello")).content == "ok"


async def test_a_connection_opened_after_a_model_is_discarded_still_completes() -> None:
    server = await asyncio.start_server(_serve, "127.0.0.1", 0)
    address = server.sockets[0].getsockname()
    gc.disable()
    try:
        await _one_call(address[1])
        await asyncio.sleep(0)
        gc.collect()
        with socket.socket() as sock:
            sock.setblocking(False)
            # Inline rather than in a task, so the socket is being watched
            # before the discarded client's own close gets to run.
            async with asyncio.timeout(5):
                await asyncio.get_running_loop().sock_connect(sock, address)
    finally:
        gc.enable()
        server.close()


def _client() -> httpx.AsyncClient:
    return make_chat_model("triage", base_url="http://127.0.0.1:1/v1", api_key="k").root_async_client._client


async def test_models_on_one_loop_share_a_client_and_keep_their_own_endpoint_and_key() -> None:
    a = make_chat_model("triage", base_url="http://a.example/v1", api_key="key-a", timeout=3)
    b = make_chat_model("triage", base_url="http://b.example/v1", api_key="key-b", timeout=9)
    assert a.root_async_client._client is b.root_async_client._client
    assert [str(m.root_async_client.base_url) for m in (a, b)] == ["http://a.example/v1/", "http://b.example/v1/"]
    assert [m.root_async_client.api_key for m in (a, b)] == ["key-a", "key-b"]
    assert [m.root_async_client.timeout for m in (a, b)] == [3, 9]


async def test_the_shared_client_keeps_no_cookies_between_models() -> None:
    """Tenants share it, so one provider session must not follow another's key."""
    seen: list[bytes] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        seen.append(await reader.readuntil(b"\r\n\r\n"))
        writer.write(b"HTTP/1.1 200 OK\r\nSet-Cookie: session=tenant-a\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    for _ in range(2):
        await _client().get(f"http://127.0.0.1:{port}/")
    server.close()
    assert len(seen) == 2
    assert b"cookie" not in seen[1].lower()


def test_each_event_loop_has_its_own_client() -> None:
    """A pooled connection belongs to the loop that opened it."""

    async def client() -> httpx.AsyncClient:
        return _client()

    assert asyncio.run(client()) is not asyncio.run(client())
