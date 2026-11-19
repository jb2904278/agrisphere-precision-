"""
ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
Audit interceptor. Writes one append-only audit_logs row for every mutating
request (POST / PUT / PATCH / DELETE) under /api/, after the response is
known, recording:
  - actor_user_id: the user get_current_user authenticated (request.state.
    user_id), or NULL for anonymous / failed-auth requests.
  - ip_address: the client address.
  - http_method, endpoint (the route template, e.g.
    /api/v1/fields/{field_id}, so entries group by endpoint) and status_code.
    Rejected requests (401 / 403 / 422 / 500) are recorded too.
  - action: the route's dotted name when it has one ("field.delete",
    "user.role_change"), otherwise "<METHOD> <endpoint>".
  - entity_type / entity_id: from the path (field_id, device_id, user_id,
    season_id), else ("endpoint", the route template).
  - details: the request payload with secrets replaced by "***" (password,
    tokens, secrets, ...), any query parameters, and anything a route adds in
    request.state.audit_details. Payloads over 4 KB keep only their size.

Design notes:
  - Plain ASGI middleware: it wraps receive/send to copy the body and the
    status code as they pass, so the route still reads the body normally.
  - The row is written in its own database session and committed, so it is
    kept even when the request itself fails and rolls back.
  - A failure to write the audit row is logged and never breaks the
    response.
  - Telemetry ingestion (device probes, high volume, not a person) is not
    audited.
"""
import json
import logging
from typing import Any, Optional
from urllib.parse import parse_qs

from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import database, models

logger = logging.getLogger(__name__)

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
EXCLUDED_ENDPOINTS = {"/api/v1/telemetry/ingest"}
SENSITIVE_KEYS = {
    "password", "new_password", "old_password", "current_password",
    "token", "access_token", "refresh_token", "api_token", "id_token",
    "secret", "client_secret", "authorization",
}
REDACTED = "***"
MAX_BODY_BYTES = 64 * 1024       # stop copying the body after this
MAX_DETAILS_BYTES = 4 * 1024     # larger payloads are summarised by size
ENTITY_PATH_PARAMS = (("field_id", "field"), ("device_id", "device"), ("user_id", "user"), ("season_id", "crop_season"))


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: (REDACTED if str(k).lower() in SENSITIVE_KEYS else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def _parse_payload(body: bytes, content_type: str, total_bytes: int, truncated: bool) -> Any:
    if not total_bytes:
        return None
    if truncated:
        return {"truncated": True, "bytes": total_bytes}
    try:
        if "application/json" in content_type:
            return redact(json.loads(body))
        if "application/x-www-form-urlencoded" in content_type:
            form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
            return redact({k: v[0] if len(v) == 1 else v for k, v in form.items()})
    except (ValueError, UnicodeDecodeError):
        return {"unparseable": True, "bytes": len(body)}
    return {"content_type": content_type or None, "bytes": len(body)}


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return value.decode("latin-1")
    return ""


def build_entry(scope: Scope, body: bytes, total_bytes: int, truncated: bool, status_code: int) -> dict:
    route = scope.get("route")
    endpoint = getattr(route, "path", None) or scope.get("path", "")
    method = scope["method"]
    route_name = getattr(route, "name", "") or ""
    action = route_name if "." in route_name else f"{method} {endpoint}"

    state = scope.get("state") or {}
    path_params = scope.get("path_params") or {}
    entity_type, entity_id = "endpoint", endpoint
    for param, kind in ENTITY_PATH_PARAMS:
        if param in path_params:
            entity_type, entity_id = kind, str(path_params[param])
            break

    details: dict = {}
    payload = _parse_payload(body, _header(scope, b"content-type"), total_bytes, truncated)
    if payload is not None:
        details["payload"] = payload
    query = scope.get("query_string", b"").decode("latin-1")
    if query:
        details["query"] = redact({k: v[0] if len(v) == 1 else v for k, v in parse_qs(query).items()})
    details.update(state.get("audit_details") or {})
    if len(json.dumps(details, default=str)) > MAX_DETAILS_BYTES:
        details = {"truncated": True, "bytes": total_bytes, **(state.get("audit_details") or {})}

    client = scope.get("client")
    return {
        "actor_user_id": state.get("user_id"),
        "action": action[:64],
        "entity_type": entity_type,
        "entity_id": entity_id[:255],
        "details": details or None,
        "ip_address": client[0][:45] if client else None,
        "http_method": method,
        "endpoint": endpoint[:255],
        "status_code": status_code,
    }


def write_entry(entry: dict) -> None:
    db = None
    try:
        db = database.SessionLocal()
        db.add(models.AuditLog(**entry))
        db.commit()
    except Exception:
        if db is not None:
            db.rollback()
        logger.exception("Could not write audit log entry for %s %s", entry.get("http_method"), entry.get("endpoint"))
    finally:
        if db is not None:
            db.close()


class AuditMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in MUTATING_METHODS
            or not scope.get("path", "").startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return

        scope.setdefault("state", {})  # shared with request.state inside the route
        chunks: list = []
        size = 0
        truncated = False
        status_code: Optional[int] = None

        async def receive_and_copy() -> Message:
            nonlocal size, truncated
            message = await receive()
            if message["type"] == "http.request":
                part = message.get("body", b"")
                size += len(part)
                if size <= MAX_BODY_BYTES:
                    chunks.append(part)
                else:
                    truncated = True
            return message

        async def send_and_watch(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive_and_copy, send_and_watch)
        finally:
            endpoint = getattr(scope.get("route"), "path", None)
            if endpoint not in EXCLUDED_ENDPOINTS:
                try:
                    entry = build_entry(scope, b"".join(chunks), size, truncated, status_code or 500)
                    await run_in_threadpool(write_entry, entry)
                except Exception:
                    logger.exception("Audit middleware failed")
