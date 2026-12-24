"""The TLS trust store for calls to this deployment's own services."""

from __future__ import annotations

import ssl
from functools import lru_cache

import httpx


@lru_cache(maxsize=1)
def internal_tls() -> ssl.SSLContext:
    """One loaded trust store for the process, passed as ``verify=``.

    ``httpx`` otherwise reads the whole CA bundle for every client it builds,
    plain ``http://`` included. Context enrichment builds several per alert, and
    the read is synchronous, so each one stalls every other triage on the loop.
    """
    return httpx.create_ssl_context()
