"""Password-verified staff enrollment, single-use recovery codes and TOTP replay protection."""

import hashlib
import json
import secrets
import uuid
from typing import Annotated

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core import audit, ratelimit
from app.core.config import get_settings
from app.core.errors import Conflict, DomainError, Forbidden, Unauthorized
from app.core.rbac import Permission, Role
from app.core.security import require, verify_password
from app.models.identity import User
from app.modules.common import Db

router = APIRouter(prefix="/auth/mfa", tags=["authentication"])


def cipher() -> Fernet:
    key = get_settings().mfa_encryption_key
    if not key:
        raise DomainError("auth.mfa_unconfigured", 503)
    return Fernet(key)


class Enrollment(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class Confirmation(Enrollment):
    challenge: str = Field(max_length=2048)
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]+$")


def staff(body: Enrollment, request: Request, db: Db) -> User:
    ratelimit.check(request, "mfa-enroll", 10)
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()).with_for_update())
    if (
        not u
        or not u.is_active
        or u.role == Role.CUSTOMER
        or not verify_password(body.password, u.password_hash)
    ):
        raise Unauthorized("auth.invalid_credentials")
    if u.mfa_secret:
        raise Conflict("auth.mfa_enrolled")
    db.info.update(actor_id=u.id, actor_role=u.role)
    return u


@router.post("/enroll")
def enroll(body: Enrollment, request: Request, db: Db) -> dict[str, str]:
    u = staff(body, request, db)
    secret = pyotp.random_base32()
    token = cipher().encrypt(json.dumps([str(u.id), u.session_version, secret]).encode()).decode()
    audit.record(db, "mfa_enrollment_started", u)
    db.commit()
    return {"secret": secret, "challenge": token}


@router.post("/confirm")
def confirm(body: Confirmation, request: Request, db: Db) -> dict[str, list[str]]:
    u = staff(body, request, db)
    try:
        uid, version, secret = json.loads(cipher().decrypt(body.challenge.encode(), ttl=600))
        if uid != str(u.id) or version != u.session_version:
            raise ValueError
        counter = pyotp.TOTP(secret).verify_and_get_timecode(body.code, valid_window=1)
    except (InvalidToken, ValueError, pyotp.OTPVerificationError) as exc:
        raise Unauthorized("auth.mfa_invalid") from exc
    u.mfa_secret = cipher().encrypt(secret.encode()).decode()
    codes = [secrets.token_hex(10) for _ in range(8)]
    u.recovery_hashes = [hashlib.sha256(c.encode()).hexdigest() for c in codes]
    u.session_version += 1
    u.mfa_counter = counter
    audit.record(db, "mfa_enrolled", u)
    db.commit()
    return {"codes": codes}


def verify_login(db: Db, u: User, code: str) -> None:
    if not u.mfa_secret:
        if u.role in get_settings().mfa_required_roles:
            raise Forbidden("auth.mfa_required")
        return
    digest = hashlib.sha256(code.encode()).hexdigest()
    if digest in (u.recovery_hashes or []):
        u.recovery_hashes = [h for h in u.recovery_hashes or [] if h != digest]
        audit.record(db, "mfa_recovery_used", u)
        return
    try:
        secret = cipher().decrypt(u.mfa_secret.encode()).decode()
        counter = pyotp.TOTP(secret).verify_and_get_timecode(code, valid_window=1)
        if counter <= (u.mfa_counter or 0):
            raise ValueError
        u.mfa_counter = counter
    except (ValueError, pyotp.OTPVerificationError) as exc:
        audit.record(db, "mfa_verification_failed", u)
        db.commit()
        raise Unauthorized("auth.mfa_invalid") from exc


@router.post("/{user_id}/reset")
def reset(
    user_id: uuid.UUID, db: Db, admin: Annotated[User, Depends(require(Permission.USERS_MANAGE))]
) -> dict[str, bool]:
    u = db.scalar(
        select(User)
        .where(User.id == user_id, User.company_id == admin.company_id)
        .with_for_update()
    )
    if not u or u.role == Role.CUSTOMER:
        raise Forbidden("auth.forbidden")
    u.mfa_secret = None
    u.mfa_counter = None
    u.recovery_hashes = None
    u.session_version += 1
    audit.record(db, "mfa_reset", u)
    db.commit()
    return {"ok": True}
