"""Import every model so Alembic autogenerate and the audit listener see them."""

from app.models.audit import AuditEvent
from app.models.base import Base
from app.models.catalog import Building, Entrance, Floor, MediaAsset, Project, Unit
from app.models.clearing import (
    ClearingAgreement,
    ClearingItem,
    ClearingSettlement,
    ClearingUnit,
)
from app.models.crm import Customer, CustomerActivity
from app.models.design import DesignRequest, DesignRequestAttachment, DesignRequestComment
from app.models.documents import Document, DocumentAccess
from app.models.identity import Company, User
from app.models.integration import (
    ExternalReference,
    IntegrationOutbox,
    ReconciliationLine,
    SyncRun,
)
from app.models.notes import EntityNote
from app.models.onboarding import ContractTemplate, ImportBatch
from app.models.requests import AuthToken, CustomerRequest, CustomerRequestEvent, Favorite
from app.models.sales import (
    Contract,
    Installment,
    Notification,
    Receipt,
    Reservation,
    ReservationInstallment,
    Sale,
)

__all__ = [
    "ContractTemplate",
    "ImportBatch",
    "AuthToken",
    "CustomerRequest",
    "CustomerRequestEvent",
    "Favorite",
    "AuditEvent",
    "Base",
    "Building",
    "ClearingAgreement",
    "ClearingItem",
    "ClearingSettlement",
    "ClearingUnit",
    "Document",
    "DocumentAccess",
    "EntityNote",
    "ReconciliationLine",
    "ReservationInstallment",
    "SyncRun",
    "Company",
    "Contract",
    "Customer",
    "CustomerActivity",
    "DesignRequest",
    "DesignRequestAttachment",
    "DesignRequestComment",
    "Entrance",
    "ExternalReference",
    "Floor",
    "Installment",
    "IntegrationOutbox",
    "MediaAsset",
    "Notification",
    "Project",
    "Receipt",
    "Reservation",
    "Sale",
    "Unit",
    "User",
]
