"""Request-scoped context (request id, actor, client IP) shared with the audit layer."""

from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RequestContext:
    request_id: str | None = None
    ip: str | None = None
    actor_id: UUID | None = None
    actor_role: str | None = None
    locale: str = "sq"


_ctx: ContextVar[RequestContext] = ContextVar("messaj_request_ctx", default=RequestContext())  # noqa: B039 - frozen dataclass


def get_context() -> RequestContext:
    return _ctx.get()


def set_context(**changes: object) -> None:
    current = _ctx.get()
    _ctx.set(RequestContext(**{**current.__dict__, **changes}))  # type: ignore[arg-type]
