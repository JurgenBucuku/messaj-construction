"""Transactional mail queue. Run python -m app.core.mail periodically."""

import json
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.models.identity import Delivery, User


def queue(db: Session, user: User, key: str, title: str, body: str) -> None:
    s = get_settings()
    if s.mail_mode == "disabled" or not s.mail_encryption_key or not user.is_active:
        return
    envelope = (
        Fernet(s.mail_encryption_key)
        .encrypt(json.dumps([user.email, title, body]).encode())
        .decode()
    )
    db.execute(
        insert(Delivery)
        .values(dedupe_key=key, envelope=envelope, attempts=0)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
    )


def update_notice(db: Session, user: User, key: str) -> None:
    sq = user.locale == "sq"
    url = f"{get_settings().mail_public_url.rstrip('/')}/{user.locale}/login"
    queue(
        db,
        user,
        key,
        "Messaj Construction · Njoftim" if sq else "Messaj Construction · Notification",
        ("Hyni për të parë përditësimin: " if sq else "Sign in to view your update: ") + url,
    )


def deliver(db: Session) -> int:
    s = get_settings()
    if s.app_env == "test" or s.mail_mode == "disabled" or not s.mail_encryption_key:
        return 0
    count = 0
    for _ in range(100):
        row = db.scalar(
            select(Delivery)
            .where(Delivery.sent_at.is_(None), Delivery.attempts < 5)
            .order_by(Delivery.attempts, Delivery.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not row:
            break
        address, title, body = json.loads(
            Fernet(s.mail_encryption_key).decrypt(row.envelope.encode())
        )
        msg = EmailMessage()
        msg["From"] = s.mail_sender
        msg["To"] = address if s.mail_mode == "smtp" else "capture@example.invalid"
        msg["Subject"] = title
        msg["Message-ID"] = f"<{row.id}@messaj.local>"
        msg.set_content(body)
        row.attempts += 1
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as server:
                if s.mail_mode == "smtp":
                    server.starttls(context=ssl.create_default_context())
                    server.login(s.smtp_user or "", s.smtp_password or "")
                server.send_message(msg)
            row.sent_at = datetime.now(UTC)
            row.envelope = ""
            count += 1
        except (OSError, smtplib.SMTPException):
            db.commit()
            break
        db.commit()
    return count


if __name__ == "__main__":
    with get_sessionmaker()() as session:
        deliver(session)
