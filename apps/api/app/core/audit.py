"""Audit trail.

Two layers write to the append-only `audit_events` table:

1. Automatic: a SQLAlchemy `before_flush` listener records create/update/delete for every
   model with `__audited__ = True`, with before/after values of the changed columns.
2. Explicit: domain services call `record()` for business actions (reserve, release, cancel,
   payment reversal) and pass the user's `reason` for corrections.

The actor comes from `session.info` (set by the auth dependency); request id and IP come
from the request context (set by `RequestContextMiddleware`). Both are written in the same
transaction as the change, so there is never a change without its audit row.
"""

import ipaddress
import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.context import get_context, set_context
from app.core.i18n import negotiate_locale
from app.models.audit import AuditEvent
from app.models.base import Base


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def _entity_id(obj: Base) -> str:
    pk = inspect(obj).identity or (getattr(obj, "id", None),)
    return ",".join(str(p) for p in pk)


def _snapshot(obj: Base) -> dict[str, Any]:
    excluded: frozenset[str] = getattr(obj, "__audit_exclude__", frozenset())
    return {
        c.key: _jsonable(getattr(obj, c.key))
        for c in inspect(obj).mapper.column_attrs
        if c.key not in excluded
    }


def _diff(obj: Base) -> tuple[dict[str, Any], dict[str, Any]]:
    excluded: frozenset[str] = getattr(obj, "__audit_exclude__", frozenset())
    state = inspect(obj)
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for attr in state.mapper.column_attrs:
        if attr.key in excluded or attr.key in ("updated_at", "version"):
            continue
        hist = state.attrs[attr.key].history
        if hist.has_changes():
            before[attr.key] = _jsonable(hist.deleted[0]) if hist.deleted else None
            after[attr.key] = _jsonable(hist.added[0]) if hist.added else None
    return before, after


def _event(session: Session, **fields: Any) -> AuditEvent:
    ctx = get_context()
    return AuditEvent(
        actor_id=session.info.get("actor_id"),
        actor_role=session.info.get("actor_role"),
        request_id=ctx.request_id,
        ip=ctx.ip,
        reason=session.info.get("audit_reason"),
        **fields,
    )


def record(
    session: Session,
    action: str,
    entity: Base,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> None:
    """Record an explicit business action in the current transaction."""
    ev = _event(
        session,
        action=action,
        entity_type=entity.__tablename__,
        entity_id=_entity_id(entity),
        before=before,
        after=after,
    )
    if reason is not None:
        ev.reason = reason
    session.add(ev)


@event.listens_for(Session, "before_flush")
def _audit_before_flush(session: Session, _ctx: Any, _instances: Any) -> None:
    # Creates are recorded after the flush, once defaults and ids are populated.
    session.info.setdefault("_audit_new", []).extend(
        obj for obj in session.new if getattr(obj, "__audited__", False)
    )
    pending: list[AuditEvent] = []
    for obj in list(session.dirty):
        if getattr(obj, "__audited__", False) and session.is_modified(obj):
            before, after = _diff(obj)
            if after:
                pending.append(
                    _event(
                        session,
                        action="update",
                        entity_type=obj.__tablename__,
                        entity_id=_entity_id(obj),
                        before=before,
                        after=after,
                    )
                )
    for obj in list(session.deleted):
        if getattr(obj, "__audited__", False):
            pending.append(
                _event(
                    session,
                    action="delete",
                    entity_type=obj.__tablename__,
                    entity_id=_entity_id(obj),
                    before=_snapshot(obj),
                    after=None,
                )
            )
    session.add_all(pending)


@event.listens_for(Session, "after_flush_postexec")
def _audit_after_flush(session: Session, _ctx: Any) -> None:
    new_objs = session.info.pop("_audit_new", [])
    # Added here, these rows are written by the follow-up flush that commit() performs.
    session.add_all(
        _event(
            session,
            action="create",
            entity_type=obj.__tablename__,
            entity_id=_entity_id(obj),
            before=None,
            after=_snapshot(obj),
        )
        for obj in new_objs
    )


def _valid_ip(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


class RequestContextMiddleware:
    """Pure ASGI middleware: request id, client IP and locale for every request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        request_id = headers.get("x-request-id") or uuid.uuid4().hex
        client = scope.get("client")
        set_context(
            request_id=request_id[:64],
            ip=_valid_ip(client[0] if client else None),
            locale=negotiate_locale(headers.get("accept-language")),
        )

        async def _send(message: Any) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        await self.app(scope, receive, _send)
