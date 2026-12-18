# ruff: noqa: E501
"""Project Import Center API: inventory imports (dry run → confirm), bulk asset mapping,
project readiness and versioned contract templates. Importing never triggers Alpha writes
and never creates sales, contracts or payments."""

from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core import storage
from app.core.config import get_settings
from app.core.errors import Conflict, DomainError, NotFound
from app.core.rbac import Permission
from app.core.security import require
from app.models.catalog import Building, Entrance, Floor, Project, Unit
from app.models.crm import Customer
from app.models.identity import Company, User
from app.models.onboarding import (
    ContractTemplate,
    ImportBatch,
    ImportKind,
    ImportStatus,
    TemplateStatus,
)
from app.models.sales import Contract, ContractStatus, ContractType, Installment, Sale
from app.modules.common import Db, customer_name
from app.modules.onboarding import inventory, mapping, readiness, templates, xlsx
from app.modules.reporting.exporters import to_pdf, to_xlsx

router = APIRouter(tags=["project-import"])
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

CanImport = Annotated[User, Depends(require(Permission.INVENTORY_IMPORT))]
CanRead = Annotated[User, Depends(require(Permission.PROJECTS_READ))]
CanContracts = Annotated[User, Depends(require(Permission.CONTRACTS_GENERATE))]
CanSettings = Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]


# Bulk mapping suggestions are part of uploading architectural material.
Editor = Annotated[User, Depends(require(Permission.ASSETS_UPLOAD))]


def _project(db: Db, project_id: uuid.UUID, user: User) -> Project:
    p = db.scalar(
        select(Project).where(Project.id == project_id, Project.company_id == user.company_id)
    )
    if p is None:
        raise NotFound("project.not_found")
    return p


def _download(body: bytes, mime: str, filename: str) -> Response:
    return Response(
        body,
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------------------------------------------------------------------------- templates
@router.get("/imports/template.xlsx")
def inventory_template(_: CanRead, sample: bool = False) -> Response:
    """Inventory workbook template (sample=true adds fictional example rows)."""
    body = xlsx.write_xlsx(inventory.template_rows(sample))
    return _download(
        body,
        XLSX_MIME,
        "messaj-inventory-sample.xlsx" if sample else "messaj-inventory-template.xlsx",
    )


# ---------------------------------------------------------------------------- inventory imports
def _parse(data: bytes, filename: str) -> dict[str, list[list[str]]]:
    max_rows = get_settings().import_max_rows
    try:
        if filename.lower().endswith(".csv"):
            return {"Units": xlsx.read_csv(data, max_rows)}
        if filename.lower().endswith(".xlsx") and data[:2] == b"PK":
            return xlsx.read_xlsx(data, max_rows)
    except xlsx.WorkbookError as exc:
        raise DomainError("import.invalid_file", 422) from exc
    raise DomainError("import.invalid_file", 415)


def _batch_out(b: ImportBatch, full: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": b.id,
        "kind": b.kind,
        "status": b.status,
        "project_id": b.project_id,
        "filename": b.filename,
        "size_bytes": b.size_bytes,
        "sha256": b.sha256,
        "summary": b.summary,
        "created_at": b.created_at,
        "created_by": b.created_by,
        "applied_at": b.applied_at,
    }
    if full:
        out["issues"] = b.issues
        out["plan"] = b.plan
    return out


@router.post("/imports/inventory", status_code=201)
def import_inventory(
    db: Db,
    user: CanImport,
    file: UploadFile,
    project_id: Annotated[uuid.UUID | None, Form()] = None,
) -> dict[str, Any]:
    """Upload + validate (dry run). Nothing is written to the inventory until confirmed."""
    if project_id:
        _project(db, project_id, user)
    limit = get_settings().import_max_bytes
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise DomainError("document.too_large", 413)
    name = Path(file.filename or "inventory.xlsx").name[:200]
    return _validated_batch(db, user, data, name, project_id)


def _validated_batch(
    db: Db, user: User, data: bytes, name: str, project_id: uuid.UUID | None
) -> dict[str, Any]:
    """Validate a workbook against the current inventory and store it as a new batch."""
    sheets = _parse(data, name)
    plan, issues, summary = inventory.validate(db, user.company_id, sheets)
    uid = uuid.uuid4()
    key = f"imports/{user.company_id}/{uid}"
    storage.put_object(key, data, XLSX_MIME if name.lower().endswith(".xlsx") else "text/csv")
    sha = hashlib.sha256(data).hexdigest()
    previous = db.scalar(
        select(ImportBatch.id).where(
            ImportBatch.company_id == user.company_id,
            ImportBatch.sha256 == sha,
            ImportBatch.status == ImportStatus.APPLIED,
        )
    )
    summary["same_file_applied_before"] = str(previous) if previous else None
    batch = ImportBatch(
        id=uid,
        company_id=user.company_id,
        project_id=project_id,
        kind=ImportKind.INVENTORY,
        status=ImportStatus.VALIDATED,
        filename=name,
        content_type=XLSX_MIME if name.lower().endswith(".xlsx") else "text/csv",
        size_bytes=len(data),
        sha256=sha,
        storage_key=key,
        summary=summary,
        issues=issues,
        plan=plan,
        created_by=user.id,
    )
    db.add(batch)
    db.commit()
    return _batch_out(batch, full=True)


@router.post("/imports/{batch_id}/reimport", status_code=201)
def reimport(batch_id: uuid.UUID, db: Db, user: CanImport) -> dict[str, Any]:
    """Import the stored file of an earlier batch again: a new dry run against today's inventory.

    Nothing is written until the new batch is confirmed. Rows already in the inventory are
    reported unchanged, so repeating an applied file is safe.
    """
    old = _batch(db, batch_id, user)
    if old.kind != ImportKind.INVENTORY:
        raise Conflict("import.state")
    return _validated_batch(
        db, user, storage.get_object(old.storage_key), old.filename, old.project_id
    )


@router.get("/imports")
def import_history(
    db: Db, user: CanRead, project_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    q = select(ImportBatch).where(
        ImportBatch.company_id == user.company_id,
        ImportBatch.kind != ImportKind.ARCHITECTURE_CONFIG,
    )
    if project_id:
        q = q.where(ImportBatch.project_id == project_id)
    return [_batch_out(b) for b in db.scalars(q.order_by(ImportBatch.created_at.desc()).limit(100))]


def _batch(db: Db, batch_id: uuid.UUID, user: User) -> ImportBatch:
    b = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.company_id == user.company_id,
            ImportBatch.kind != ImportKind.ARCHITECTURE_CONFIG,
        )
    )
    if b is None:
        raise NotFound("import.not_found")
    return b


@router.get("/imports/{batch_id}")
def import_detail(batch_id: uuid.UUID, db: Db, user: CanRead) -> dict[str, Any]:
    return _batch_out(_batch(db, batch_id, user), full=True)


@router.get("/imports/{batch_id}/report.csv")
def import_report(batch_id: uuid.UUID, db: Db, user: CanRead) -> Response:
    """Row-level validation report (errors and warnings) for correcting the workbook."""
    b = _batch(db, batch_id, user)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["sheet", "row", "field", "level", "code", "details"])
    for i in b.issues:
        w.writerow(
            [
                i["sheet"],
                i["row"],
                i["field"],
                i["level"],
                i["code"],
                "; ".join(f"{k}={v}" for k, v in i["params"].items()),
            ]
        )
    for kind, items in b.plan.items():
        for it in items:
            w.writerow(
                [
                    kind,
                    it.get("row", ""),
                    it.get("code", it.get("level", "")),
                    "info",
                    it["action"],
                    ",".join(it.get("changes", [])),
                ]
            )
    return _download(("﻿" + buf.getvalue()).encode("utf-8"), "text/csv", f"import-report-{b.id}.csv")


@router.post("/imports/{batch_id}/apply")
def apply_import(batch_id: uuid.UUID, db: Db, user: CanImport) -> dict[str, Any]:
    """Confirm: re-validate against the current inventory and write it in one transaction."""
    b = db.scalar(
        select(ImportBatch)
        .where(
            ImportBatch.id == batch_id,
            ImportBatch.company_id == user.company_id,
            ImportBatch.kind == ImportKind.INVENTORY,
        )
        .with_for_update()
    )
    if b is None:
        raise NotFound("import.not_found")
    if b.status != ImportStatus.VALIDATED:
        raise Conflict("import.state")
    sheets = _parse(storage.get_object(b.storage_key), b.filename)
    plan, issues, summary = inventory.validate(db, user.company_id, sheets)
    if summary["errors"]:
        b.issues, b.summary = (
            issues,
            summary | {"same_file_applied_before": b.summary.get("same_file_applied_before")},
        )
        db.commit()
        raise DomainError("import.has_errors", 409)
    project_id = inventory.apply(db, user.company_id, plan)
    b.plan, b.issues = plan, issues
    b.summary = summary | {"same_file_applied_before": b.summary.get("same_file_applied_before")}
    b.status = ImportStatus.APPLIED
    b.applied_by = user.id
    b.applied_at = datetime.now(UTC)
    b.project_id = b.project_id or project_id
    db.commit()
    return _batch_out(b, full=True)


@router.post("/imports/{batch_id}/cancel")
def cancel_import(batch_id: uuid.UUID, db: Db, user: CanImport) -> dict[str, Any]:
    b = _batch(db, batch_id, user)
    if b.status != ImportStatus.VALIDATED:
        raise Conflict("import.state")
    b.status = ImportStatus.CANCELLED
    db.commit()
    return _batch_out(b)


# ---------------------------------------------------------------------------- bulk asset mapping
class SuggestIn(BaseModel):
    filenames: list[Annotated[str, Field(max_length=255)]] = Field(max_length=500)


@router.post("/projects/{project_id}/assets/suggest")
def suggest_mapping(
    project_id: uuid.UUID, body: SuggestIn, db: Db, user: Editor
) -> list[dict[str, Any]]:
    """Mapping suggestions from file names (configurable conventions). Review required."""
    return mapping.jsonable(mapping.suggest(db, _project(db, project_id, user), body.filenames))


@router.post("/projects/{project_id}/assets/manifest")
def manifest_mapping(
    project_id: uuid.UUID, db: Db, user: Editor, file: UploadFile
) -> list[dict[str, Any]]:
    """Mapping from a CSV/XLSX manifest (columns as in the template's Asset Mapping sheet)."""
    p = _project(db, project_id, user)
    data = file.file.read(get_settings().import_max_bytes + 1)
    if len(data) > get_settings().import_max_bytes:
        raise DomainError("document.too_large", 413)
    name = (file.filename or "").lower()
    try:
        if name.endswith(".csv"):
            rows = xlsx.read_csv(data, 5000)
        elif name.endswith(".xlsx"):
            book = {k.lower(): v for k, v in xlsx.read_xlsx(data, 5000).items()}
            rows = book.get("asset mapping") or next(iter(book.values()), [])
        else:
            raise DomainError("import.invalid_file", 415)
    except xlsx.WorkbookError as exc:
        raise DomainError("import.invalid_file", 422) from exc
    header_at = next(
        (i for i, r in enumerate(rows) if r and r[0].strip().lower() == "filename"), None
    )
    if header_at is None:
        raise DomainError("import.invalid_file", 422)
    header = [h.strip().lower() for h in rows[header_at]]
    records = [
        {h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(header)}
        for r in rows[header_at + 1 :]
        if r and r[0] and not r[0].startswith("#")
    ]
    return mapping.jsonable(mapping.from_manifest(db, p, records))


# ---------------------------------------------------------------------------- readiness
@router.get("/projects/{project_id}/readiness")
def project_readiness(project_id: uuid.UUID, db: Db, user: CanRead) -> dict[str, Any]:
    return readiness.compute(db, _project(db, project_id, user))


@router.get("/projects/{project_id}/readiness.{fmt}")
def readiness_export(
    project_id: uuid.UUID, fmt: Literal["xlsx", "pdf", "csv"], db: Db, user: CanRead
) -> Response:
    p = _project(db, project_id, user)
    r = readiness.compute(db, p)
    columns = [
        {"key": k, "label": label, "type": "text"}
        for k, label in (
            ("item", "Item"),
            ("status", "Status"),
            ("done", "Done"),
            ("total", "Total"),
            ("required", "Required"),
            ("details", "Details"),
        )
    ]
    rows = [
        {
            "item": i["key"]
            + (f" {i['params'].get('building')}" if i["params"].get("building") else ""),
            "status": i["status"],
            "done": i["done"] if i["done"] is not None else "",
            "total": i["total"] if i["total"] is not None else "",
            "required": "yes" if i["required"] else "",
            "details": "; ".join(
                f"{k}={v}"
                for k, v in i["params"].items()
                if k != "building" and v not in (None, [], {})
            ),
        }
        for i in r["items"]
    ]
    title = f"Project readiness — {p.code}"
    sub = "READY" if r["ready"] else "Missing: " + ", ".join(r["missing"])
    stem = f"readiness-{p.code.lower()}"
    if fmt == "xlsx":
        return _download(to_xlsx(title, sub, columns, rows, {}), XLSX_MIME, stem + ".xlsx")
    if fmt == "pdf":
        return _download(to_pdf(title, sub, columns, rows, {}), "application/pdf", stem + ".pdf")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=[c["key"] for c in columns])
    w.writeheader()
    w.writerows(rows)
    return _download(("﻿" + buf.getvalue()).encode(), "text/csv", stem + ".csv")


# ---------------------------------------------------------------------------- contract templates
def _template_out(t: ContractTemplate) -> dict[str, Any]:
    return {
        "id": t.id,
        "code": t.code,
        "contract_type": t.contract_type,
        "locale": t.locale,
        "version": t.version,
        "status": t.status,
        "filename": t.filename,
        "sha256": t.sha256,
        "size_bytes": t.size_bytes,
        "placeholders": t.placeholders,
        "created_at": t.created_at,
    }


@router.get("/contract-templates/placeholders")
def template_placeholders(_: CanContracts) -> dict[str, str]:
    return templates.PLACEHOLDERS


@router.get("/contract-templates")
def list_templates(db: Db, user: CanContracts) -> list[dict[str, Any]]:
    q = select(ContractTemplate).where(ContractTemplate.company_id == user.company_id)
    return [
        _template_out(t)
        for t in db.scalars(q.order_by(ContractTemplate.code, ContractTemplate.version.desc()))
    ]


TemplateType = Literal["RESERVATION", "PROMISE", "FINAL", "REVOCATION", "AMENDMENT", "CLEARING"]


@router.post("/contract-templates", status_code=201)
def upload_template(
    db: Db,
    user: CanSettings,
    file: UploadFile,
    contract_type: Annotated[TemplateType, Form()],
    locale: Annotated[Literal["sq", "en"], Form()] = "sq",
) -> dict[str, Any]:
    """New template version (DRAFT). Only DOCX with known placeholders is accepted."""
    limit = get_settings().template_max_bytes
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise DomainError("document.too_large", 413)
    name = Path(file.filename or "template.docx").name[:200]
    if not name.lower().endswith(".docx"):
        raise DomainError("template.invalid", 415)
    try:
        used, unknown = templates.inspect(data)
    except templates.TemplateError as exc:
        raise DomainError("template.invalid", 422) from exc
    if unknown:
        raise DomainError("template.invalid", 422)
    code = f"{contract_type.lower()}_{locale}"
    version = 1 + max(
        db.scalars(
            select(ContractTemplate.version).where(
                ContractTemplate.company_id == user.company_id, ContractTemplate.code == code
            )
        ),
        default=0,
    )
    uid = uuid.uuid4()
    key = f"contract-templates/{user.company_id}/{uid}.docx"
    storage.put_object(key, data, DOCX_MIME)
    t = ContractTemplate(
        id=uid,
        company_id=user.company_id,
        code=code,
        contract_type=contract_type,
        locale=locale,
        version=version,
        status=TemplateStatus.DRAFT,
        filename=name,
        storage_key=key,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        placeholders=used,
        created_by=user.id,
    )
    db.add(t)
    db.commit()
    return _template_out(t)


def _template(db: Db, template_id: uuid.UUID, user: User) -> ContractTemplate:
    t = db.scalar(
        select(ContractTemplate).where(
            ContractTemplate.id == template_id, ContractTemplate.company_id == user.company_id
        )
    )
    if t is None:
        raise NotFound("template.invalid")
    return t


@router.post("/contract-templates/{template_id}/activate")
def activate_template(template_id: uuid.UUID, db: Db, user: CanSettings) -> dict[str, Any]:
    """Make this version the one used for new contracts; previous versions are retired
    (kept: contracts generated with them keep their reference)."""
    t = _template(db, template_id, user)
    for other in db.scalars(
        select(ContractTemplate).where(
            ContractTemplate.company_id == user.company_id,
            ContractTemplate.code == t.code,
            ContractTemplate.status == TemplateStatus.ACTIVE,
        )
    ):
        other.status = TemplateStatus.RETIRED
    t.status = TemplateStatus.ACTIVE
    db.commit()
    return _template_out(t)


@router.get("/contract-templates/{template_id}/file")
def template_file(template_id: uuid.UUID, db: Db, user: CanContracts) -> Response:
    t = _template(db, template_id, user)
    return _download(storage.get_object(t.storage_key), DOCX_MIME, t.filename)


def _sample_values() -> dict[str, str]:
    return {k: f"[{k}]" for k in templates.PLACEHOLDERS}


@router.get("/contract-templates/{template_id}/preview")
def template_preview(template_id: uuid.UUID, db: Db, user: CanContracts) -> Response:
    """The template rendered with placeholder names, to check layout before activation."""
    t = _template(db, template_id, user)
    body = templates.render(storage.get_object(t.storage_key), _sample_values())
    return _download(body, DOCX_MIME, f"preview-{t.code}-v{t.version}.docx")


def contract_values(db: Db, contract: Contract) -> dict[str, str]:
    sale = db.get(Sale, contract.sale_id) if contract.sale_id else None
    unit = db.get(Unit, sale.unit_id) if sale else None
    floor = db.get(Floor, unit.floor_id) if unit else None
    building = db.get(Building, unit.building_id) if unit else None
    project = db.get(Project, building.project_id) if building else None
    entrance = db.get(Entrance, unit.entrance_id) if unit and unit.entrance_id else None
    customer = db.get(Customer, sale.customer_id) if sale else None
    company = db.get(Company, project.company_id) if project else None
    lines = []
    if sale:
        for inst in db.scalars(
            select(Installment).where(Installment.sale_id == sale.id).order_by(Installment.seq)
        ):
            lines.append(
                f"{inst.seq}. {inst.due_date.isoformat()} — {inst.amount} {sale.currency} ({inst.planned_method})"
            )
    loc = contract.locale or "sq"

    def s(v: object) -> str:
        return "" if v is None else str(v)

    return {
        "company.name": s(company.name if company else ""),
        "customer.full_name": customer_name(customer) if customer else "",
        "customer.id_number": s(customer.id_number if customer else ""),
        "customer.address": s(customer.address if customer else ""),
        "customer.phone": s(customer.phone if customer else ""),
        "customer.email": s(customer.email if customer else ""),
        "project.name": (project.name.get(loc) or project.name.get("sq") or project.code)
        if project
        else "",
        "project.address": s(project.address if project else ""),
        "building.code": s(building.code if building else ""),
        "entrance.code": s(entrance.code if entrance else ""),
        "floor.level": s(floor.level if floor else ""),
        "unit.code": s(unit.code if unit else ""),
        "unit.type": s(unit.unit_type if unit else ""),
        "unit.gross_area": s(unit.gross_area if unit else ""),
        "unit.contract_area": s(
            (sale.contract_area if sale else None) or (unit.contract_area if unit else None) or ""
        ),
        "agreement.price_per_m2": s(sale.negotiated_price_per_m2 if sale else ""),
        "agreement.total": s(sale.final_price if sale else ""),
        "agreement.currency": s(sale.currency if sale else "EUR"),
        "agreement.payment_method": s(sale.settlement_method if sale else ""),
        "agreement.installments": "; ".join(lines),
        "contract.number": contract.number,
        "contract.type": s(contract.contract_type),
        "contract.rep": s(contract.rep_number),
        "contract.kol": s(contract.kol_number),
        "contract.date": (contract.notarized_on or contract.created_at.date()).isoformat(),
        "contract.notary": s(contract.notary_name),
    }


@router.post("/contracts/{contract_id}/docx")
def render_contract_docx(
    contract_id: uuid.UUID, db: Db, user: CanContracts, template_id: uuid.UUID | None = None
) -> Response:
    """Fill the active (or given) DOCX template with the contract's agreed terms.

    The result is a working draft for review; it never changes the contract's status. The
    template version is recorded on draft/pending contracts only — signed contracts keep
    the version they were generated with."""
    contract = db.get(Contract, contract_id)
    sale = db.get(Sale, contract.sale_id) if contract and contract.sale_id else None
    if contract is None or (
        sale
        and db.scalar(
            select(Project.company_id)
            .join(Building)
            .join(Unit, Unit.building_id == Building.id)
            .where(Unit.id == sale.unit_id)
        )
        != user.company_id
    ):
        raise NotFound("contract.not_found")
    if template_id:
        t = _template(db, template_id, user)
    else:
        code = f"{ContractType(contract.contract_type).value.lower()}_{contract.locale or 'sq'}"
        found = db.scalar(
            select(ContractTemplate).where(
                ContractTemplate.company_id == user.company_id,
                ContractTemplate.code == code,
                ContractTemplate.status == TemplateStatus.ACTIVE,
            )
        )
        if found is None:
            raise NotFound("template.invalid")
        t = found
    body = templates.render(storage.get_object(t.storage_key), contract_values(db, contract))
    if contract.status in (
        ContractStatus.DRAFT,
        ContractStatus.PENDING_APPROVAL,
        ContractStatus.ISSUED,
    ):
        contract.template_id = t.id
        contract.template_version = t.version
        db.commit()
    return _download(body, DOCX_MIME, f"{contract.number}-v{t.version}.docx")
