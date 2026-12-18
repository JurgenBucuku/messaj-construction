"""PostgreSQL-backed atomic one-minute throttling shared by API workers."""

import hashlib

from fastapi import Request
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import DomainError


def check(request: Request, bucket: str, per_minute: int | None = None) -> None:
    limit = per_minute or get_settings().public_rate_limit_per_minute
    host = request.client.host if request.client else "unknown"
    key = hashlib.sha256(f"{bucket}:{host}".encode()).hexdigest()
    with get_engine().begin() as conn:
        conn.execute(text("DELETE FROM rate_windows WHERE expires < now() - interval '1 hour'"))
        allowed = conn.scalar(
            text("""
            INSERT INTO rate_windows(key,hits,expires) VALUES (:key,1,now()+interval '1 minute')
            ON CONFLICT (key) DO UPDATE SET
              hits=CASE WHEN rate_windows.expires<=now() THEN 1 ELSE rate_windows.hits+1 END,
              expires=CASE WHEN rate_windows.expires<=now() THEN excluded.expires
                ELSE rate_windows.expires END
            WHERE rate_windows.expires<=now() OR rate_windows.hits<:limit RETURNING hits
        """),
            {"key": key, "limit": limit},
        )
    if allowed is None:
        raise DomainError("rate_limited", 429)
