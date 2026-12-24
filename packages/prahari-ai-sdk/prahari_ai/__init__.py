"""Emit AI-estate telemetry to Prahari from inside an agent or LLM app.

Prahari could already ingest an organisation's OpenAI and Anthropic *audit logs*
— who minted an API key, who was made an owner. That is control-plane
governance and says nothing about what the agents did once running. This is the
runtime half: tool calls, model invocations and guardrail findings, landing in
the same pipeline as every other security signal.

    from prahari_ai import PrahariAiClient

    prahari = PrahariAiClient(
        endpoint="https://prahari.example.com/v1/inbox/<runtime-token>",
        finding_endpoint="https://prahari.example.com/v1/inbox/<finding-token>",
        agent_id="support-bot",
    )

    prahari.tool_call("search_tickets", on_behalf_of="alice@example.com")
    prahari.finding("prompt_injection", "Instruction override in retrieved doc")

Prompt and response content is hashed by default and never transmitted unless
the caller opts in. See `redaction.py`.
"""

from prahari_ai.client import PrahariAiClient
from prahari_ai.redaction import CaptureMode, RedactedText, redact, secret_kinds

__all__ = [
    "PrahariAiClient",
    "CaptureMode",
    "RedactedText",
    "redact",
    "secret_kinds",
]
