"""Password hashing, revocable login sessions and FastAPI auth/RBAC dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import CompoundSelect, Select, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.rbac import PROJECT_ASSIGNED_PROFILES, Permission, Role, has_permission
from app.models.catalog import Building, Unit
from app.models.identity import LoginSession, ProjectGrant, UnitGrant, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)
SESSION_ACTIVITY_HEADER = "X-Messaj-Session-Activity"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def _idle_limit(role: Role) -> timedelta:
    settings = get_settings()
    privileged = has_permission(role, Permission.SALES_READ) or has_permission(
        role, Permission.PAYMENTS_READ
    )
    return timedelta(
        minutes=settings.session_privileged_idle_minutes
        if privileged
        else settings.session_idle_minutes
    )


def create_access_token(db: Session, user: User) -> str:
    s = get_settings()
    now = datetime.now(UTC).replace(microsecond=0)
    expires = now + timedelta(minutes=s.jwt_expires_minutes)
    sid = uuid4()
    db.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id,
            or_(
                LoginSession.expires_at <= now,
                LoginSession.last_active_at <= now - _idle_limit(user.role),
            ),
        )
    )
    db.add(LoginSession(id=sid, user_id=user.id, last_active_at=now, expires_at=expires))
    claims = {
        "sub": str(user.id),
        "jti": str(sid),
        "version": user.session_version or 0,
        "role": user.role,
        "iat": now,
        "exp": expires,
    }
    return jwt.encode(claims, s.jwt_secret, algorithm=s.jwt_algorithm)


def _identity(token: str) -> tuple[UUID, UUID, int]:
    s = get_settings()
    try:
        claims = jwt.decode(
            token,
            s.jwt_secret,
            algorithms=[s.jwt_algorithm],
            options={"require": ["sub", "jti", "version", "iat", "exp"]},
        )
        return UUID(claims["sub"]), UUID(claims["jti"]), int(claims["version"])
    except (jwt.PyJWTError, AttributeError, KeyError, TypeError, ValueError) as exc:
        raise Unauthorized("auth.not_authenticated") from exc


def decode_token(token: str) -> UUID:
    return _identity(token)[0]


@dataclass(frozen=True)
class SessionAccess:
    user: User
    session_id: UUID
    deadline: datetime

    @property
    def remaining_ms(self) -> int:
        return max(0, int((self.deadline - datetime.now(UTC)).total_seconds() * 1000))


def get_current_session(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> SessionAccess:
    if not token:
        raise Unauthorized("auth.not_authenticated")
    uid, sid, version = _identity(token)
    user = db.get(User, uid)
    if (
        user is None
        or not user.is_active
        or user.session_version != version
        or (user.role in get_settings().mfa_required_roles and not user.mfa_secret)
    ):
        raise Unauthorized("auth.not_authenticated")
    now = datetime.now(UTC)
    limit = _idle_limit(user.role)
    active_session = (
        LoginSession.id == sid,
        LoginSession.user_id == uid,
        LoginSession.expires_at > now,
        LoginSession.last_active_at > now - limit,
    )
    if request.headers.get(SESSION_ACTIVITY_HEADER) == "passive":
        session = db.execute(
            select(LoginSession.last_active_at, LoginSession.expires_at).where(*active_session)
        ).one_or_none()
    else:
        # Check and advance in one statement so a late request cannot renew an expired login.
        session = db.execute(
            update(LoginSession)
            .where(*active_session)
            .values(last_active_at=func.greatest(LoginSession.last_active_at, now))
            .returning(LoginSession.last_active_at, LoginSession.expires_at)
        ).one_or_none()
        db.commit()
    if session is None:
        raise Unauthorized("auth.not_authenticated")
    # The audit listener reads the actor from the session (see app/core/audit.py).
    db.info["actor_id"] = user.id
    db.info["actor_role"] = user.role
    return SessionAccess(user, sid, min(session.expires_at, session.last_active_at + limit))


CurrentSession = Annotated[SessionAccess, Depends(get_current_session)]


def get_current_user(session: CurrentSession) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission, *, project_scoped: bool = False) -> Callable[[User], User]:
    """Dependency factory: `user: User = Depends(require(Permission.UNITS_READ))`."""

    def _checker(user: CurrentUser) -> User:
        if not has_permission(user.role, permission) or (
            is_project_restricted(user) and not project_scoped
        ):
            raise Forbidden("auth.forbidden")
        return user

    return _checker


def is_project_restricted(user: User) -> bool:
    return user.role in PROJECT_ASSIGNED_PROFILES or (
        user.project_restricted and user.role not in (Role.ADMIN, Role.CUSTOMER)
    )


def project_grants(user: User) -> Select[UUID]:
    return select(ProjectGrant.project_id).where(ProjectGrant.user_id == user.id)


def require_project(db: Session, user: User, project_id: UUID) -> None:
    if (
        is_project_restricted(user)
        and db.scalar(project_grants(user).where(ProjectGrant.project_id == project_id)) is None
    ):
        raise NotFound("project.not_found")


def assigned_units(user: User) -> Select[UUID]:
    return select(UnitGrant.unit_id).where(UnitGrant.user_id == user.id)


def visible_units(user: User) -> Select[UUID]:
    query = select(Unit.id)
    if is_project_restricted(user):
        query = query.join(Building, Building.id == Unit.building_id).where(
            or_(Building.project_id.in_(project_grants(user)), Unit.id.in_(assigned_units(user)))
        )
    return query


def navigation_projects(user: User) -> CompoundSelect[UUID]:
    return (
        select(Building.project_id)
        .join(Unit, Unit.building_id == Building.id)
        .where(Unit.id.in_(visible_units(user)))
        .union(project_grants(user))
    )


def require_unit(db: Session, user: User, unit_id: UUID) -> None:
    if (
        is_project_restricted(user)
        and db.scalar(select(Unit.id).where(Unit.id == unit_id, Unit.id.in_(visible_units(user))))
        is None
    ):
        raise NotFound("unit.not_found")
