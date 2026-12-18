"""Scanned contracts and supporting documents (FR-024).

Upload -> server-side type/size validation -> SHA-256 -> private bucket (QUARANTINE)
-> malware scan -> AVAILABLE or REJECTED. Downloads stream through the API after an
authorization check and are written to the access log; storage URLs are never exposed.
"""

import hashlib
import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core import mail, storage
from app.core.audit import _valid_ip
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission, may_upload_document
from app.core.security import (
    is_project_restricted,
    project_grants,
    require,
    require_project,
    require_unit,
    visible_units,
)
from app.models.catalog import Project, Unit
from app.models.clearing import ClearingAgreement, ClearingUnit
from app.models.crm import Customer
from app.models.documents import Document, DocumentAccess, DocumentStatus, DocumentType
from app.models.identity import User
from app.models.sales import Contract, Sale
from app.modules.access import clearing_access, contracts_access, require_record, sales_access
from app.modules.common import Db, user_names
from app.modules.documents.scanner import scan, sniff

router = APIRouter(prefix="/documents", tags=["documents"])
CanRead = Annotated[User, Depends(require(Permission.DOCUMENTS_READ, project_scoped=True))]
DOWNLOADABLE = (DocumentStatus.AVAILABLE, DocumentStatus.SUPERSEDED, DocumentStatus.ARCHIVED)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    doc_type: DocumentType
    status: DocumentStatus
    contract_id: uuid.UUID | None
    sale_id: uuid.UUID | None
    customer_id: uuid.UUID | None
    unit_id: uuid.UUID | None
    clearing_agreement_id: uuid.UUID | None
    project_id: uuid.UUID | None = None
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    version: int
    replaces_id: uuid.UUID | None
    scan_result: str | None
    uploaded_by: uuid.UUID | None
    uploaded_by_name: str | None = None
    archived_reason: str | None
    customer_visible: bool = False
    created_at: datetime


class ArchiveIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AccessOut(BaseModel):
    id: uuid.UUID
    action: str
    user_id: uuid.UUID | None
    user_name: str | None = None
    ip: str | None
    occurred_at: datetime


def document_rows(db: Session, docs: list[Document]) -> list[DocumentOut]:
    names = user_names(db, {d.uploaded_by for d in docs})
    return [
        DocumentOut.model_validate(d).model_copy(
            update={"uploaded_by_name": names.get(d.uploaded_by)}
        )
        for d in docs
    ]


def _log(db: Session, doc: Document, user: User, action: str, request: Request | None) -> None:
    ip = request.client.host if request and request.client else None
    db.add(DocumentAccess(document_id=doc.id, user_id=user.id, action=action, ip=_valid_ip(ip)))


def document_scope(user: User):
    sale = Document.sale_id.in_(sales_access(user))
    contract = Document.contract_id.in_(contracts_access(user))
    clearing = Document.clearing_agreement_id.in_(clearing_access(user))
    unit = Document.unit_id.in_(visible_units(user))
    project = Document.project_id.in_(project_grants(user))
    # All populated property links must be authorized. Direct customer-only records
    # are global identity evidence and require a global authorized workspace.
    return and_(
        or_(sale, contract, clearing, unit, project),
        or_(Document.project_id.is_(None), project),
        or_(Document.sale_id.is_(None), sale),
        or_(Document.contract_id.is_(None), contract),
        or_(Document.clearing_agreement_id.is_(None), clearing),
        or_(Document.unit_id.is_(None), unit),
        or_(Document.customer_id.is_(None), sale, contract, clearing),
    )


def store_document(
    db: Session,
    *,
    data: bytes,
    filename: str,
    doc_type: DocumentType,
    uploaded_by: uuid.UUID | None,
    contract_id: uuid.UUID | None = None,
    sale_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    clearing_agreement_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    replaces_id: uuid.UUID | None = None,
    actor: User | None = None,
) -> Document:
    """Validate, scan and persist one document (used by the API and the demo seed)."""
    mime = sniff(data, filename)
    previous: Document | None = None
    if replaces_id is not None:
        previous = db.scalar(select(Document).where(Document.id == replaces_id).with_for_update())
        if previous is None:
            raise NotFound("document.not_found")
        if actor is not None:
            _get(db, previous.id, actor)
        if previous.status not in (DocumentStatus.AVAILABLE, DocumentStatus.ARCHIVED):
            raise Conflict("document.invalid_state")
        if any(
            supplied is not None and supplied != old
            for supplied, old in (
                (contract_id, previous.contract_id),
                (sale_id, previous.sale_id),
                (customer_id, previous.customer_id),
                (unit_id, previous.unit_id),
                (clearing_agreement_id, previous.clearing_agreement_id),
                (project_id, previous.project_id),
            )
        ):
            raise Conflict("document.invalid_state")
        contract_id = previous.contract_id
        sale_id = previous.sale_id
        customer_id = previous.customer_id
        unit_id = previous.unit_id
        clearing_agreement_id = previous.clearing_agreement_id
        project_id = previous.project_id
    if project_id is not None:
        project = db.get(Project, project_id)
        if project is None or (actor is not None and project.company_id != actor.company_id):
            raise NotFound("project.not_found")
        # Project-level documents (permits, specifications) belong to project authors.
        if actor is not None and not has_permission(actor.role, Permission.PROJECTS_WRITE):
            raise Forbidden("auth.forbidden")
        if actor is not None:
            require_project(db, actor, project_id)
    if contract_id is not None:
        contract = db.get(Contract, contract_id)
        if contract is None:
            raise NotFound("contract.not_found")
        if (sale_id is not None and sale_id != contract.sale_id) or (
            clearing_agreement_id is not None
            and clearing_agreement_id != contract.clearing_agreement_id
        ):
            raise Conflict("document.invalid_state")
        sale_id = contract.sale_id
        clearing_agreement_id = contract.clearing_agreement_id
    if sale_id is not None:
        sale = db.get(Sale, sale_id)
        if sale is None:
            raise NotFound("sale.not_found")
        if (customer_id is not None and customer_id != sale.customer_id) or (
            unit_id is not None and unit_id != sale.unit_id
        ):
            raise Conflict("document.invalid_state")
        customer_id = sale.customer_id
        unit_id = sale.unit_id
    if unit_id is not None and db.get(Unit, unit_id) is None:
        raise NotFound("unit.not_found")
    if customer_id is not None and db.get(Customer, customer_id) is None:
        raise NotFound("customer.not_found")
    if clearing_agreement_id is not None:
        agreement = db.get(ClearingAgreement, clearing_agreement_id)
        if agreement is None:
            raise NotFound("clearing.not_found")
        if customer_id is not None and customer_id != agreement.customer_id:
            raise Conflict("document.invalid_state")
        if (
            unit_id is not None
            and db.scalar(
                select(ClearingUnit.id)
                .where(
                    ClearingUnit.agreement_id == agreement.id,
                    ClearingUnit.unit_id == unit_id,
                )
                .limit(1)
            )
            is None
        ):
            raise Conflict("document.invalid_state")
        customer_id = agreement.customer_id
    if doc_type == DocumentType.OWNERSHIP_CERTIFICATE and unit_id is None:
        raise DomainError("document.no_owner", 422)
    if not any((contract_id, sale_id, customer_id, unit_id, clearing_agreement_id, project_id)):
        raise DomainError("document.no_owner", 422)

    if actor is not None and (is_project_restricted(actor) or actor.role == Role.SALES_AGENT):
        if contract_id is not None:
            require_record(db, contracts_access(actor), contract_id, "contract.not_found")
        if sale_id is not None:
            require_record(db, sales_access(actor), sale_id, "sale.not_found")
        if clearing_agreement_id is not None:
            require_record(db, clearing_access(actor), clearing_agreement_id, "clearing.not_found")
        if unit_id is not None:
            require_unit(db, actor, unit_id)
        if is_project_restricted(actor) and not any(
            (sale_id, contract_id, clearing_agreement_id, project_id)
        ):
            if unit_id is None or customer_id is not None:
                raise Forbidden("auth.forbidden")

    doc_id = uuid.uuid4()
    key = f"private/documents/{doc_id}"
    storage.put_object(key, data, mime)
    doc = Document(
        id=doc_id,
        doc_type=doc_type,
        status=DocumentStatus.QUARANTINE,
        contract_id=contract_id,
        sale_id=sale_id,
        customer_id=customer_id,
        unit_id=unit_id,
        clearing_agreement_id=clearing_agreement_id,
        project_id=project_id,
        original_filename=filename[-255:],
        mime_type=mime,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
        version=(previous.version + 1) if previous else 1,
        replaces_id=previous.id if previous else None,
        uploaded_by=uploaded_by,
    )
    db.add(doc)
    db.flush()
    result = scan(data, mime)
    doc.scan_result = result.detail[:200]
    doc.status = DocumentStatus.AVAILABLE if result.clean else DocumentStatus.REJECTED
    if result.clean and previous is not None:
        previous.status = DocumentStatus.SUPERSEDED
    return doc


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload(
    request: Request,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DOCUMENTS_UPLOAD, project_scoped=True))],
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[DocumentType, Form()] = DocumentType.OTHER,
    contract_id: Annotated[uuid.UUID | None, Form()] = None,
    sale_id: Annotated[uuid.UUID | None, Form()] = None,
    customer_id: Annotated[uuid.UUID | None, Form()] = None,
    unit_id: Annotated[uuid.UUID | None, Form()] = None,
    clearing_agreement_id: Annotated[uuid.UUID | None, Form()] = None,
    project_id: Annotated[uuid.UUID | None, Form()] = None,
    replaces_id: Annotated[uuid.UUID | None, Form()] = None,
) -> DocumentOut:
    from app.core.config import get_settings

    previous = _get(db, replaces_id, user) if replaces_id else None
    if not may_upload_document(user.role, doc_type) or (
        previous and not may_upload_document(user.role, previous.doc_type)
    ):
        raise Forbidden("document.role_type")
    data = await file.read(get_settings().document_max_bytes + 1)
    doc = store_document(
        db,
        data=data,
        filename=file.filename or "document",
        doc_type=doc_type,
        uploaded_by=user.id,
        contract_id=contract_id,
        sale_id=sale_id,
        customer_id=customer_id,
        unit_id=unit_id,
        clearing_agreement_id=clearing_agreement_id,
        project_id=project_id,
        replaces_id=replaces_id,
        actor=user,
    )
    _log(db, doc, user, "upload", request)
    db.commit()
    return document_rows(db, [doc])[0]


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Db,
    user: CanRead,
    contract_id: uuid.UUID | None = None,
    sale_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    clearing_agreement_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    include_archived: bool = True,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[DocumentOut]:
    q = select(Document).order_by(Document.created_at.desc()).limit(limit)
    if is_project_restricted(user):
        q = q.where(document_scope(user))
    for col, value in (
        (Document.contract_id, contract_id),
        (Document.sale_id, sale_id),
        (Document.customer_id, customer_id),
        (Document.unit_id, unit_id),
        (Document.clearing_agreement_id, clearing_agreement_id),
        (Document.project_id, project_id),
    ):
        if value is not None:
            q = q.where(col == value)
    if not include_archived:
        q = q.where(Document.status != DocumentStatus.ARCHIVED)
    return document_rows(db, list(db.scalars(q)))


def _get(db: Session, document_id: uuid.UUID, user: User) -> Document:
    query = select(Document).where(Document.id == document_id)
    if is_project_restricted(user):
        query = query.where(document_scope(user))
    doc = db.scalar(query)
    if doc is None:
        raise NotFound("document.not_found")
    return doc


@router.get("/{document_id}/content")
def content(
    document_id: uuid.UUID,
    request: Request,
    db: Db,
    user: CanRead,
    disposition: Annotated[str, Query(pattern="^(inline|attachment)$")] = "attachment",
) -> Response:
    doc = _get(db, document_id, user)
    if doc.status not in DOWNLOADABLE:
        # Quarantined or rejected files are never served.
        raise Conflict("document.not_available")
    data = storage.get_object(doc.storage_key)
    if hashlib.sha256(data).hexdigest() != doc.sha256:
        raise Conflict("document.integrity")
    _log(db, doc, user, "preview" if disposition == "inline" else "download", request)
    db.commit()
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": (
                f"{disposition}; filename*=UTF-8''{quote(doc.original_filename)}"
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{document_id}/archive", response_model=DocumentOut)
def archive(
    document_id: uuid.UUID,
    body: ArchiveIn,
    request: Request,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DOCUMENTS_MANAGE, project_scoped=True))],
) -> DocumentOut:
    doc = _get(db, document_id, user)
    if doc.status not in (DocumentStatus.AVAILABLE, DocumentStatus.SUPERSEDED):
        raise Conflict("document.invalid_state")
    db.info["audit_reason"] = body.reason
    doc.status = DocumentStatus.ARCHIVED
    doc.archived_reason = body.reason
    _log(db, doc, user, "archive", request)
    db.commit()
    db.info.pop("audit_reason", None)
    return document_rows(db, [doc])[0]


class ShareIn(BaseModel):
    customer_visible: bool


@router.post("/{document_id}/share", response_model=DocumentOut)
def share(
    document_id: uuid.UUID,
    body: ShareIn,
    request: Request,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DOCUMENTS_MANAGE, project_scoped=True))],
) -> DocumentOut:
    """Show or hide a document in the owning customer's portal. Explicit, logged, reversible.
    Only documents that belong to a customer (directly, via a sale or a contract) qualify."""
    doc = _get(db, document_id, user)
    if body.customer_visible:
        if doc.status != DocumentStatus.AVAILABLE:
            raise Conflict("document.invalid_state")
        if doc.customer_id is None and doc.sale_id is None and doc.contract_id is None:
            raise Conflict("document.not_shareable")
    if body.customer_visible and not doc.customer_visible:
        owners = set()
        if doc.customer_id:
            owners.add(doc.customer_id)
        if doc.sale_id:
            owners.update(db.scalars(select(Sale.customer_id).where(Sale.id == doc.sale_id)))
        if doc.contract_id:
            owners.update(
                db.scalars(
                    select(Sale.customer_id).join(Contract).where(Contract.id == doc.contract_id)
                )
            )
        for recipient in db.scalars(
            select(User).where(User.customer_id.in_(owners), User.is_active.is_(True))
        ):
            mail.update_notice(db, recipient, f"document:{doc.id}:{recipient.id}:{uuid.uuid4()}")
    doc.customer_visible = body.customer_visible
    _log(db, doc, user, "share" if body.customer_visible else "unshare", request)
    db.commit()
    return document_rows(db, [doc])[0]


@router.get("/{document_id}/access", response_model=list[AccessOut])
def access_log(
    document_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DOCUMENTS_MANAGE, project_scoped=True))],
) -> list[AccessOut]:
    _get(db, document_id, user)
    rows = list(
        db.scalars(
            select(DocumentAccess)
            .where(DocumentAccess.document_id == document_id)
            .order_by(DocumentAccess.occurred_at.desc())
        )
    )
    names = user_names(db, {r.user_id for r in rows})
    return [
        AccessOut(
            id=r.id,
            action=r.action,
            user_id=r.user_id,
            user_name=names.get(r.user_id),
            ip=str(r.ip) if r.ip else None,
            occurred_at=r.occurred_at,
        )
        for r in rows
    ]
