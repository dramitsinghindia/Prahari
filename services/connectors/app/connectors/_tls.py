"""Certificate checking for servers that sign their own certificate."""

from __future__ import annotations

import ssl

from app.connectors.base import Field

TLS_FIELDS = (
    Field(
        "ca_cert",
        "textarea",
        "CA Certificate",
        required=False,
        help_text="Only when the server's certificate is signed by your own authority. Paste its CA certificate.",
    ),
    Field(
        "verify_tls",
        "boolean",
        "Verify TLS Certificate",
        required=False,
        default=True,
        help_text="Leave on. Off is for a lab only.",
    ),
)


def tls_verify(verify: bool, ca_cert: str | None) -> bool | ssl.SSLContext:
    """What httpx's ``verify`` takes for these two fields."""
    if verify and (ca_cert or "").strip():
        return ssl.create_default_context(cadata=(ca_cert or "").strip())
    return bool(verify)
