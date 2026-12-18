import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import audit, mail, ratelimit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import DomainError, Forbidden, NotFound, Unauthorized
from app.core.rbac import Role, permissions_for
from app.core.security import (
    CurrentSession,
    create_access_token,
    hash_password,
    is_project_restricted,
    verify_password,
)
from app.models.crm import Customer
from app.models.identity import Company, LoginSession, User
from app.models.requests import AuthToken, AuthTokenKind
from app.modules.auth.mfa import verify_login
from app.modules.crm.router import next_reference

log = logging.getLogger("messaj.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


class TokenOut(BaseModel):
    access_token: str
    expires_in: int
    token_type: str = "bearer"  # noqa: S105


class SessionOut(BaseModel):
    session_remaining_ms: int


class MeOut(SessionOut):
    id: str
    email: str
    full_name: str
    role: Role
    locale: str
    permissions: list[str]
    is_customer: bool = False
    project_restricted: bool = False


@router.post("/login", response_model=TokenOut, summary="Log in (OAuth2 password flow)")
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
    request: Request,
    response: Response,
    otp: Annotated[str, Form(max_length=64)] = "",
) -> TokenOut:
    ratelimit.check(request, "login", per_minute=get_settings().login_rate_limit_per_minute)
    user = db.scalar(
        select(User).where(User.email == form.username.lower().strip()).with_for_update()
    )
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise Unauthorized("auth.invalid_credentials")
    if (
        user.role == Role.CUSTOMER
        and user.email_verified_at is None
        and get_settings().require_email_verification
    ):
        raise Forbidden("auth.email_not_verified")
    db.info.update(actor_id=user.id, actor_role=user.role)
    verify_login(db, user, otp)
    audit.record(db, "login", user)
    token = create_access_token(db, user)
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return TokenOut(access_token=token, expires_in=get_settings().jwt_expires_minutes * 60)


@router.get("/me", response_model=MeOut, summary="Current user and effective permissions")
def me(session: CurrentSession, response: Response) -> MeOut:
    user = session.user
    response.headers["Cache-Control"] = "private, no-store"
    return MeOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        locale=user.locale,
        permissions=sorted(p.value for p in permissions_for(user.role)),
        project_restricted=is_project_restricted(user),
        is_customer=user.role == Role.CUSTOMER,
        session_remaining_ms=session.remaining_ms,
    )


@router.post("/session/activity", response_model=SessionOut)
def activity(session: CurrentSession, response: Response) -> SessionOut:
    response.headers["Cache-Control"] = "private, no-store"
    return SessionOut(session_remaining_ms=session.remaining_ms)


@router.post("/logout", status_code=204)
def logout(session: CurrentSession, db: Annotated[Session, Depends(get_db)]) -> Response:
    db.execute(delete(LoginSession).where(LoginSession.id == session.session_id))
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


# ---------------------------------------------------------------------- self-service
# Public registration creates CUSTOMER accounts only. The role is fixed on the server and
# is not part of the request schema, so a client cannot ask for a privileged role.

Db = Annotated[Session, Depends(get_db)]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _issue(db: Session, user: User, kind: AuthTokenKind) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            kind=kind,
            token_hash=_hash(token),
            expires_at=datetime.now(UTC) + timedelta(minutes=get_settings().auth_token_ttl_minutes),
        )
    )
    verify = kind == AuthTokenKind.VERIFY_EMAIL
    action = "?verify=" if verify else "?mode=reset&token="
    titles = (
        ("Verifikoni adresën e emailit", "Verify your email")
        if verify
        else ("Rivendosni fjalëkalimin", "Reset your password")
    )
    url = f"{get_settings().mail_public_url.rstrip('/')}/{user.locale}/login{action}{token}"
    mail.queue(db, user, "auth:" + _hash(token), titles[0 if user.locale == "sq" else 1], url)
    return token


def _dev_token(token: str) -> str | None:
    """Tokens are e-mailed in production. Outside production (no mail service in the dev
    stack) they are returned so the flow can be completed and tested."""
    if (
        get_settings().app_env not in ("development", "test")
        or get_settings().mail_mode != "disabled"
    ):
        return None
    return token


def _consume(db: Session, token: str, kind: AuthTokenKind) -> User:
    t = db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == _hash(token), AuthToken.kind == kind)
        .with_for_update()
    )
    if t is None or t.used_at is not None or t.expires_at < datetime.now(UTC):
        raise DomainError("auth.token_invalid", status_code=400)
    user = db.get(User, t.user_id)
    if user is None or not user.is_active:
        raise DomainError("auth.token_invalid", status_code=400)
    t.used_at = datetime.now(UTC)
    return user


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=10, max_length=128)
    locale: Literal["sq", "en"] = "sq"
    consent: bool
    website: str | None = None  # honeypot: humans leave it empty


class FlowOut(BaseModel):
    ok: bool = True
    verification_required: bool = False
    dev_token: str | None = None


@router.post("/register", response_model=FlowOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Db, request: Request) -> FlowOut:
    s = get_settings()
    if not s.customer_registration_enabled:
        raise NotFound("auth.registration_disabled")
    ratelimit.check(request, "register")
    if body.website:
        return FlowOut(verification_required=s.require_email_verification)  # silently drop bots
    if not body.consent:
        raise DomainError("auth.consent_required", status_code=422)
    email = body.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        # Same answer as success: do not reveal which addresses have accounts.
        log.info("registration attempt for an existing address")
        return FlowOut(verification_required=s.require_email_verification)
    company_id = db.scalar(select(Company.id).order_by(Company.created_at).limit(1))
    if company_id is None:
        raise DomainError("auth.registration_unavailable", status_code=503)
    first, _, last = body.full_name.strip().partition(" ")
    customer = Customer(
        company_id=company_id,
        first_name=first,
        last_name=last or None,
        email=email,
        phone=body.phone,
        preferred_locale=body.locale,
    )
    db.add(customer)
    db.flush()
    customer.reference_code = next_reference(db)
    user = User(
        company_id=company_id,
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=Role.CUSTOMER,
        locale=body.locale,
        customer_id=customer.id,
        email_verified_at=None if s.require_email_verification else datetime.now(UTC),
    )
    db.add(user)
    db.flush()
    db.info.update(actor_id=user.id, actor_role=user.role)
    audit.record(db, "register", user)
    token = _issue(db, user, AuthTokenKind.VERIFY_EMAIL) if s.require_email_verification else None
    db.commit()
    log.info("customer registered; verification e-mail queued")
    return FlowOut(
        verification_required=s.require_email_verification,
        dev_token=_dev_token(token) if token else None,
    )


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


@router.post("/verify-email", response_model=FlowOut)
def verify_email(body: TokenIn, db: Db) -> FlowOut:
    user = _consume(db, body.token, AuthTokenKind.VERIFY_EMAIL)
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    db.commit()
    return FlowOut()


class ForgotIn(BaseModel):
    email: EmailStr


@router.post("/password/forgot", response_model=FlowOut)
def forgot_password(body: ForgotIn, db: Db, request: Request) -> FlowOut:
    ratelimit.check(request, "forgot")
    user = db.scalar(select(User).where(User.email == body.email.lower().strip()))
    if user is None or not user.is_active:
        return FlowOut()  # no account enumeration
    token = _issue(db, user, AuthTokenKind.RESET_PASSWORD)
    db.commit()
    return FlowOut(dev_token=_dev_token(token))


class ResetIn(TokenIn):
    password: str = Field(min_length=10, max_length=128)


@router.post("/password/reset", response_model=FlowOut)
def reset_password(body: ResetIn, db: Db, request: Request) -> FlowOut:
    ratelimit.check(request, "password-reset")
    user = _consume(db, body.token, AuthTokenKind.RESET_PASSWORD)
    user.session_version += 1
    user.password_hash = hash_password(body.password)
    if user.role == Role.CUSTOMER and user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)  # the mailbox was just proven
    db.info.update(actor_id=user.id, actor_role=user.role)
    audit.record(db, "password_reset", user)
    db.commit()
    return FlowOut()
