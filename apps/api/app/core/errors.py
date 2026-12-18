"""Domain errors rendered as localized JSON: {"code": ..., "message": ...}."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.context import get_context
from app.core.i18n import issue_text, t


class DomainError(Exception):
    status_code = 400

    def __init__(self, code: str, status_code: int | None = None, *, details: Any = None) -> None:
        super().__init__(code)
        self.code = code
        self.details = details
        if status_code is not None:
            self.status_code = status_code


class NotFound(DomainError):
    status_code = 404


class Conflict(DomainError):
    status_code = 409


class Forbidden(DomainError):
    status_code = 403


class Unauthorized(DomainError):
    status_code = 401


class ValidationIssues(DomainError):
    """Row-level validation issues (same format as the import's dry run), HTTP 422."""

    status_code = 422

    def __init__(self, issues: list[dict[str, Any]], code: str = "structure.invalid") -> None:
        super().__init__(code)
        self.issues = issues


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        locale = get_context().locale
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else {}
        if "/architecture/" in request.url.path or request.url.path.endswith("/architecture"):
            headers["Cache-Control"] = "no-store"
        content: dict[str, Any] = {"code": exc.code, "message": t(exc.code, locale)}
        if exc.details is not None:
            content["details"] = exc.details
        if isinstance(exc, ValidationIssues):
            issues = [i | {"message": issue_text(i, locale)} for i in exc.issues]
            content["issues"] = issues
            content["message"] += " " + " · ".join(i["message"] for i in issues)
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
            headers=headers,
        )
