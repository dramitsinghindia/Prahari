"""Keycloak connector: sign-in and administration events from one realm.

Two lists of the Admin REST API, both needing only the ``view-events`` role:

* ``GET /admin/realms/{realm}/events``: sign-ins, failures, password and
  second-factor changes, brute-force lockouts.
* ``GET /admin/realms/{realm}/admin-events``: what administrators changed.

Neither is recorded unless the realm's event settings say so, and both then read
as empty, so the connection test checks those settings.

Differences between versions, all handled here:

* From 26.8 the admin API refuses a token without the ``kc-admin-api`` scope.
  Older servers do not know the scope and refuse to issue a token that asks for it.
* Older servers take ``dateFrom`` as a day, not a time, and return newest first.
* Older servers give an event no id.

Severity: a lockout means Keycloak itself judged the sign-ins an attack, so it is
high and raises an alert, as does granting an administrator role. A single failure
is medium: stored, and counted by the brute-force and password-spray rules.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import httpx
import structlog

from app.connectors._tls import TLS_FIELDS, tls_verify
from app.connectors.base import BaseConnector, Capability, ConnectorSchema, Field

logger = structlog.get_logger()

_SCOPE = "kc-admin-api"
_PAGE = 500
_MAX_PAGES = 40
#: Roles that let their holder take over the realm.
_ADMIN_ROLES = {"admin", "realm-admin", "manage-realm", "manage-users", "manage-clients", "manage-authorization", "impersonation"}
_HIGH = {"USER_DISABLED_BY_PERMANENT_LOCKOUT", "USER_DISABLED_BY_TEMPORARY_LOCKOUT"}
#: Token addresses that do not know the scope, or whose client was not given it.
_without_scope: set[str] = set()
_MEDIUM = {"REMOVE_TOTP", "REMOVE_CREDENTIAL", "IMPERSONATE"}


class KeycloakConnector(BaseConnector):
    """Keycloak user and admin events."""

    connector_id = "keycloak"
    connector_name = "Keycloak"
    connector_category = "iam"

    checkpoint_time_field = ("row_time",)
    checkpoint_id_field = ("row_id",)

    @classmethod
    def capabilities(cls) -> tuple[Capability, ...]:
        return (Capability.PULL_ALERTS, Capability.PULL_LOGS)

    @classmethod
    def schema(cls) -> ConnectorSchema:
        return ConnectorSchema(
            connector_id=cls.connector_id,
            connector_name=cls.connector_name,
            category=cls.connector_category,
            description="Keycloak sign-ins, failures, lockouts and administrator changes for one realm.",
            docs_url="/docs/connectors/keycloak",
            fields=[
                Field(
                    "base_url",
                    "string",
                    "Keycloak URL",
                    placeholder="https://sso.example.internal",
                    help_text="Without /realms. Servers before version 17 need /auth at the end.",
                ),
                Field("realm", "string", "Realm", placeholder="corp"),
                Field("client_id", "string", "Client ID", help_text="A confidential client of that realm with a service account."),
                Field("client_secret", "secret", "Client Secret"),
                *TLS_FIELDS,
            ],
        )

    def __init__(self, base_url: str, realm: str, client_id: str, client_secret: str, ca_cert: str = "", verify_tls: bool = True):
        self._base_url = base_url.strip().rstrip("/")
        self._realm = quote(realm.strip(), safe="")
        self._client_id = client_id.strip()
        self._client_secret = client_secret
        self._ca_cert = ca_cert
        self._verify_tls = verify_tls

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=30.0, verify=tls_verify(self._verify_tls, self._ca_cert))

    async def _headers(self, client: httpx.AsyncClient) -> dict[str, str]:
        url = f"{self._base_url}/realms/{self._realm}/protocol/openid-connect/token"
        form = {"grant_type": "client_credentials", "client_id": self._client_id, "client_secret": self._client_secret}
        # Keycloak records a refused scope as a failed sign-in, so ask once and remember.
        resp = await client.post(url, data=form if url in _without_scope else {**form, "scope": _SCOPE})
        if resp.status_code == 400 and "invalid_scope" in resp.text:
            _without_scope.add(url)
            resp = await client.post(url, data=form)
        resp.raise_for_status()
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def _admin(self, path: str) -> str:
        return f"{self._base_url}/admin/realms/{self._realm}/{path}"

    async def test_connection(self) -> dict[str, Any]:
        result: dict[str, Any] = {"success": False, "connector": self.connector_id}
        try:
            async with self._client() as client:
                headers = await self._headers(client)
                resp = await client.get(self._admin("events/config"), headers=headers)
                resp.raise_for_status()
                config = resp.json()
        except httpx.HTTPStatusError as exc:
            status, signing_in = exc.response.status_code, "/protocol/openid-connect/" in str(exc.request.url)
            if signing_in:
                reason = "Keycloak refused the client; check the realm, client ID and secret, and that its service account is on"
            elif status == 401:
                _without_scope.clear()
                reason = f"Keycloak refused the token; add the {_SCOPE} client scope to this client (needed from version 26.8)"
            elif status == 403:
                reason = "the client's service account needs the realm-management role view-events"
            else:
                reason = f"unexpected status {status}"
            return {**result, "error": reason}
        except httpx.RequestError as exc:
            return {**result, "error": f"network error: {exc}"}
        except (KeyError, TypeError, ValueError) as exc:
            return {**result, "error": f"the reply was not Keycloak's; check the URL and certificate: {exc}"}
        if not config.get("eventsEnabled"):
            return {**result, "error": "this realm does not save events; in Realm settings, Events, turn on Save events"}
        if not config.get("adminEventsEnabled"):
            return {**result, "success": True, "warning": "administrator changes are not saved; turn on Save admin events to receive them"}
        return {**result, "success": True}

    async def fetch_alerts(self, since_seconds: int = 300) -> list[dict[str, Any]]:
        """New events since the cursor. A failed read raises, so the poll is recorded as failed."""
        oldest = datetime.now(UTC) - timedelta(seconds=self.contiguous_since_seconds(since_seconds))
        rows: list[dict[str, Any]] = []
        async with self._client() as client:
            headers = await self._headers(client)
            for path in ("events", "admin-events"):
                rows += await self._read(client, headers, path, oldest)
        # A lockout and an administrator are named only by id; a sign-in gives the name.
        names = {
            row["userId"]: row["details"]["username"] for row in rows if row.get("userId") and (row.get("details") or {}).get("username")
        }
        return [self.normalize({**row, "known_users": names}) for row in self.apply_checkpoint(rows)]

    async def _read(self, client: httpx.AsyncClient, headers: dict[str, str], path: str, oldest: datetime) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"dateFrom": int(oldest.timestamp() * 1000), "direction": "asc", "max": _PAGE}
        rows: dict[str, dict[str, Any]] = {}
        for page_number in range(_MAX_PAGES):
            resp = await client.get(self._admin(path), headers=headers, params={**params, "first": page_number * _PAGE})
            if resp.status_code == 400 and page_number == 0:
                params["dateFrom"] = (oldest - timedelta(days=1)).strftime("%Y-%m-%d")
                resp = await client.get(self._admin(path), headers=headers, params={**params, "first": 0})
            resp.raise_for_status()
            page = resp.json()
            for event in page:
                when = datetime.fromtimestamp(int(event["time"]) / 1000, UTC)
                # Reading the events signs in, which is itself an event.
                own = str(event.get("type") or "").startswith("CLIENT_LOGIN") and event.get("clientId") == self._client_id
                if when < oldest or own and event.get("error") in (None, "invalid_request"):
                    continue
                key = event.get("id") or hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()[:32]
                rows[str(key)] = {**event, "row_id": str(key), "row_time": when.isoformat()}
            if len(page) < _PAGE:
                break
        else:
            logger.warning("connector.paging.page_cap_reached", feed=f"keycloak.{path}", pages=_MAX_PAGES, rows=len(rows))
        return list(rows.values())

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        names = raw.get("known_users") or {}
        raw = {key: value for key, value in raw.items() if key != "known_users"}
        event = self._admin_event(raw) if raw.get("operationType") else self._user_event(raw)
        event["user"] = event["username"] = names.get(event["user"], event["user"])
        when = raw.get("row_time")
        if not when and raw.get("time"):
            when = datetime.fromtimestamp(int(raw["time"]) / 1000, UTC).isoformat()
        event = {
            "source": self.connector_id,
            "category": self.connector_category,
            "external_id": raw.get("id") or raw.get("row_id"),
            "timestamp": when,
            "realm": raw.get("realmId"),
            **event,
            "raw_event": raw,
        }
        return {key: value for key, value in event.items() if value not in (None, "")}

    @staticmethod
    def _user_event(raw: dict[str, Any]) -> dict[str, Any]:
        kind = str(raw.get("type") or "EVENT")
        details = raw.get("details") or {}
        error = raw.get("error") or ""
        failed = bool(error) or kind.endswith("_ERROR")
        severity = "high" if kind in _HIGH else "medium" if failed or kind in _MEDIUM else "info"
        name = kind.removesuffix("_ERROR").replace("_", " ").capitalize()
        user = details.get("username") or raw.get("userId")
        client = f" on client {raw['clientId']}" if raw.get("clientId") else ""
        return {
            "severity": severity,
            "title": f"Keycloak: {name}" + (" failed" if failed else ""),
            "description": f"{name}{' failed' if failed else ''} for {user or 'an unknown user'}{client}."
            + (f" Reason: {(error or details.get('reason') or '').replace('_', ' ')}." if error or details.get("reason") else ""),
            # The names the brute-force and password-spray rules count.
            "event_type": "authentication" if kind in ("LOGIN", "LOGIN_ERROR") else f"keycloak.{kind.lower()}",
            "outcome": "failure" if failed else "success",
            "outcome_reason": error or None,
            "user": user,
            "username": user,
            "user_id": raw.get("userId"),
            "src_ip": raw.get("ipAddress"),
            "session_id": raw.get("sessionId"),
            "application": raw.get("clientId"),
        }

    @staticmethod
    def _admin_event(raw: dict[str, Any]) -> dict[str, Any]:
        operation, resource = str(raw["operationType"]), str(raw.get("resourceType") or "resource")
        auth = raw.get("authDetails") or {}
        granted: set[str] = set()
        if operation == "CREATE" and "ROLE_MAPPING" in resource:
            try:
                granted = {str(role.get("name")) for role in json.loads(raw.get("representation") or "[]")} & _ADMIN_ROLES
            except (AttributeError, TypeError, ValueError):
                granted = set()  # the realm does not keep the detail, or it is cut short
        what = f"{operation.lower()} {resource.replace('_', ' ').lower()}"
        path = raw.get("resourcePath") or ""
        return {
            "severity": "high" if granted else "low",
            "title": "Keycloak: administrator role granted" if granted else f"Keycloak admin: {what}",
            "description": f"{what.capitalize()} at {path}." + (f" Roles: {', '.join(sorted(granted))}." if granted else ""),
            "event_type": f"keycloak.admin.{operation.lower()}",
            "outcome": "failure" if raw.get("error") else "success",
            "user": auth.get("userId"),
            "username": auth.get("userId"),
            "src_ip": auth.get("ipAddress"),
            "resource": path,
        }
