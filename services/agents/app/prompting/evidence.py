"""The facts of an alert, as lines a model can judge.

``services/ingest`` stores the vendor's own payload as a JSON *string* under
``raw_event["raw_data"]``, beside OCSF envelope fields. The prompt builders
rendered ``raw_event`` through a summariser that skips ``raw_data`` by name and
stops after ten alphabetical lines, so on a real alert the model was shown
``activity.location.client: dict(0 keys)`` and none of what happened. The
specialists took the first eight keys of the alert alphabetically and never
reached ``raw_event`` at all.

This decodes the payload and projects it to ``path: value`` lines:

* the vendor's fields, with containers flattened away and envelope plumbing left
  out, widest first, so a deep structure cannot crowd out the top-level facts;
* fields the vendor sent *empty*, by name. ``changeTicket`` present and null is
  evidence, and is different from a source that has no such field;
* a stated count of anything the budget left out.

It is a projection, not the raw log: nothing here emits JSON, so the
``LLMInputContract`` still refuses a payload that arrives unprojected.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.investigator.prompt_sanitizer import sanitize_text

#: Characters of evidence per prompt. About 1,500 tokens, which leaves room for
#: the system prompt and context blocks in a small local model's window.
MAX_EVIDENCE_CHARS = 6000
_MAX_VALUE_CHARS = 300
_MAX_LIST_ITEMS = 12
_MAX_NESTED_ITEMS = 5
_MAX_EMPTY_NAMES = 20
_MAX_DEPTH = 6

#: Identity and envelope plumbing: says how the event travelled, not what happened.
_PLUMBING = frozenset(
    {
        "id",
        "tenant_id",
        "tenant_uid",
        "event_id",
        "incident_id",
        "external_id",
        "connector_id",
        "source_connector_id",
        "source_event_ids",
        "ingest_time",
        "ingested_time",
        "raw_data",
        "_raw",
        "_time",
        "punct",
        "class_uid",
        "class_name",
        "category_uid",
        "category_name",
        "activity_id",
        "type_uid",
        "severity_id",
        "observables",
    }
)
#: Envelope blocks with no vendor fact in them, skipped at the top level only: a
#: vendor's own nested ``metadata`` (a Kubernetes object, say) is evidence.
_ENVELOPE_BLOCKS = frozenset({"metadata", "title", "message", "severity", "source"})
#: Wrappers whose name adds nothing to the path of what is inside them.
_TRANSPARENT = frozenset({"raw_event", "Event", "EventData", "System"})
#: A value under one of these names is a credential, not a description of one.
_CREDENTIAL = re.compile(
    r"(?:^|[._-])(?:password|passwd|pwd|secret|client_?secret|api_?key|access_?token|refresh_?token|"
    r"id_?token|session_?token|authorization|cookie|set-cookie|private_?key|secret_?access_?key)$",
    re.IGNORECASE,
)


def _decoded_payload(event: Mapping[str, Any]) -> Mapping[str, Any] | None:
    raw = event.get("raw_data")
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, Mapping) and raw else None


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    return " ".join(sanitize_text(str(value), max_len=_MAX_VALUE_CHARS).split())


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str | list | tuple | Mapping) and not value)


def _walk(node: Any, path: str, depth: int) -> Iterable[tuple[int, str, Any]]:
    """``(depth, path, scalar-or-None)`` for every fact under *node*."""
    if _is_empty(node):
        if path:
            yield depth, path, None
        return
    if isinstance(node, Mapping):
        if depth >= _MAX_DEPTH:
            yield depth, path, f"(nested structure, {len(node)} fields)"
            return
        for key, value in node.items():
            name = str(key)
            if name in _PLUMBING or (depth == 0 and name in _ENVELOPE_BLOCKS):
                continue
            if name in _TRANSPARENT and isinstance(value, Mapping):
                # Same depth: a wrapper is not a level of detail.
                yield from _walk(value, path, max(depth, 1))
                continue
            yield from _walk(value, f"{path}.{name}" if path else name, depth + 1)
        return
    if isinstance(node, list | tuple):
        if all(not isinstance(item, Mapping | list | tuple) for item in node):
            shown = ", ".join(_text(item) for item in node[:_MAX_LIST_ITEMS])
            more = f" (+{len(node) - _MAX_LIST_ITEMS} more)" if len(node) > _MAX_LIST_ITEMS else ""
            yield depth, path, shown + more
            return
        for index, item in enumerate(node[:_MAX_NESTED_ITEMS]):
            yield from _walk(item, f"{path}[{index}]", depth + 1)
        if len(node) > _MAX_NESTED_ITEMS:
            yield depth, path, f"(+{len(node) - _MAX_NESTED_ITEMS} more entries)"
        return
    yield depth, path, node


def evidence_fields(raw_alert: Mapping[str, Any] | None, *, exclude: Iterable[str] = ()) -> tuple[list[tuple[str, str]], list[str]]:
    """``([(path, value)], [names sent empty])`` for *raw_alert*, widest first.

    *exclude* names top-level alert keys the caller already renders itself.
    """
    alert = raw_alert or {}
    skip = {*exclude, "raw_event"}
    found: list[tuple[int, str, Any]] = []

    event = alert.get("raw_event")
    if isinstance(event, Mapping):
        found += _walk(_decoded_payload(event) or event, "", 0)
    elif event:
        found += _walk(event, "raw_event", 1)
    # Whatever else a caller put on the alert. An absent value here is the
    # platform's own unset column, so it is not reported as sent empty.
    rest = {k: v for k, v in alert.items() if k not in skip and not _is_empty(v)}
    found += [row for row in _walk(rest, "", 0) if row[2] is not None]

    fields: list[tuple[str, str]] = []
    empty: list[str] = []
    seen: set[tuple[str, str]] = set()
    for _depth, path, value in sorted(found, key=lambda row: row[0]):
        name = " ".join(sanitize_text(path, max_len=120).split())
        if value is None:
            if name not in empty:
                empty.append(name)
            continue
        text = "(credential withheld)" if _CREDENTIAL.search(path) else _text(value)
        # A connector hoists vendor fields to its own top level, so the same
        # fact is often present twice under one leaf name.
        key = (name.rsplit(".", 1)[-1].lower(), text)
        if text and key not in seen:
            seen.add(key)
            fields.append((name, text))
    named = {name for name, _ in fields}
    return fields, [name for name in empty if name not in named]


def render_evidence(raw_alert: Mapping[str, Any] | None, *, exclude: Iterable[str] = (), max_chars: int = MAX_EVIDENCE_CHARS) -> str:
    """The evidence block of a prompt, or ``""`` when the alert carries none."""
    fields, empty = evidence_fields(raw_alert, exclude=exclude)
    lines: list[str] = []
    used = omitted = 0
    for name, text in fields:
        line = f"{name}: {text}"
        if used + len(line) > max_chars:
            omitted += 1
            continue
        lines.append(line)
        used += len(line) + 1
    if empty:
        more = f" (+{len(empty) - _MAX_EMPTY_NAMES} more)" if len(empty) > _MAX_EMPTY_NAMES else ""
        lines.append(f"Fields the source sent empty: {', '.join(empty[:_MAX_EMPTY_NAMES])}{more}")
    if omitted:
        lines.append(f"({omitted} further field(s) omitted for length)")
    return "\n".join(lines)
