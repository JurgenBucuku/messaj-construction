"""Session expiry, passive requests, and independent sign-ins."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import Role
from app.core.security import SESSION_ACTIVITY_HEADER
from app.models.identity import LoginSession

from .factories import make_world

pytestmark = pytest.mark.db
AUTH = "/api/v1/auth"
PASSIVE = {SESSION_ACTIVITY_HEADER: "passive"}


def _login(client: TestClient, role: Role) -> tuple[dict[str, str], UUID]:
    response = client.post(
        AUTH + "/login", data={"username": role.value.lower() + "@t.test", "password": "pw"}
    )
    assert response.status_code == 200
    assert response.json()["expires_in"] == 480 * 60
    token = response.json()["access_token"]
    settings = get_settings()
    claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    assert claims["exp"] - claims["iat"] == 480 * 60
    return {"Authorization": f"Bearer {token}"}, UUID(claims["jti"])


def _age(db: Session, sid: UUID, *, idle: int = 0, absolute: bool = False) -> None:
    now = datetime.now(UTC)
    values = {"last_active_at": now - timedelta(seconds=idle)}
    if absolute:
        values["expires_at"] = now - timedelta(seconds=1)
    db.execute(update(LoginSession).where(LoginSession.id == sid).values(**values))
    db.commit()


@pytest.mark.parametrize(
    ("role", "minutes"),
    [
        (Role.ADMIN, 5),
        (Role.FINANCE, 5),
        (Role.SALES_AGENT, 5),
        (Role.ARCHITECT, 15),
    ],
)
def test_idle_limits_and_real_activity(
    client: TestClient, db: Session, role: Role, minutes: int
) -> None:
    make_world(db)
    headers, sid = _login(client, role)
    assert (
        (minutes - 1) * 60_000
        < (client.get(AUTH + "/me", headers=headers | PASSIVE).json()["session_remaining_ms"])
        <= minutes * 60_000
    )
    _age(db, sid, idle=minutes * 60 - 20)
    client.get("/api/v1/projects", headers=headers | PASSIVE).raise_for_status()
    passive = client.get(AUTH + "/me", headers=headers | PASSIVE).json()["session_remaining_ms"]
    assert 0 < passive <= 20_000
    activity = client.post(AUTH + "/session/activity", headers=headers)
    assert activity.status_code == 200
    assert activity.json()["session_remaining_ms"] > (minutes - 1) * 60_000
    _age(db, sid, idle=minutes * 60 + 1)
    assert client.get(AUTH + "/me", headers=headers | PASSIVE).status_code == 401
    assert client.post(AUTH + "/session/activity", headers=headers).status_code == 401
    assert client.get("/api/v1/projects", headers=headers).status_code == 401


def test_absolute_limit_and_revocation_apply_to_one_login(client: TestClient, db: Session) -> None:
    make_world(db)
    first, first_id = _login(client, Role.ARCHITECT)
    second, _ = _login(client, Role.ARCHITECT)
    _age(db, first_id, absolute=True)
    assert client.post(AUTH + "/session/activity", headers=first).status_code == 401
    assert client.get(AUTH + "/me", headers=second | PASSIVE).status_code == 200
    third, _ = _login(client, Role.ARCHITECT)
    assert client.post(AUTH + "/logout", headers=second).status_code == 204
    assert client.get(AUTH + "/me", headers=second).status_code == 401
    assert client.get(AUTH + "/me", headers=third | PASSIVE).status_code == 200


def test_tokens_from_before_session_tracking_require_a_new_login(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    user = world["users"][Role.ARCHITECT]  # type: ignore[index]
    settings = get_settings()
    now = datetime.now(UTC)
    legacy_token = jwt.encode(
        {
            "sub": str(user.id),
            "version": user.session_version,
            "iat": now,
            "exp": now + timedelta(hours=1),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    assert (
        client.get(AUTH + "/me", headers={"Authorization": f"Bearer {legacy_token}"}).status_code
        == 401
    )
