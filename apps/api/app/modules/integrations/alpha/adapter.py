"""AlphaWeb accounting adapter (interface; live request schemas not yet verified).

Candidate endpoints identified during earlier Financieri.al research (base
https://node.alpha.al/, see https://documenter.getpostman.com/view/23428837/2s7YtUjtrK):
  POST /klientpost         customers           POST /klientGjendje      customer balances
  POST /dergoShitjeBlerje  sales/purchase docs POST /arkaBanka         cash/bank transactions
  POST /artikujpost, /furnitorepost, /magazinatpost, /njesiteBazepost, /nivelTVSHpost,
  POST /importoEksportin   candidate document import
None of them is assumed verified for Messaj Construction: payloads are built only after the schemas
are confirmed against an Alpha TEST company.

The domain never calls Alpha directly. Business code writes an `IntegrationOutbox` row in
the same transaction as the sale/receipt; a worker (`dispatch_pending`) later sends it via
an `AlphaAdapter`. Only these DTOs and the adapter know Alpha's wire format.

Status of each capability must be explicit (see docs/architecture.md section 9):
confirmed | mocked | blocked. Nothing here is built against assumed endpoints.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol


class Capability(StrEnum):
    UPSERT_CUSTOMER = "upsert_customer"
    CREATE_SALES_INVOICE = "create_sales_invoice"
    RECORD_COLLECTION = "record_collection"
    RECORD_COST = "record_cost"  # phase 2: project cost allocation (to investigate)
    RECORD_CLEARING = "record_clearing"  # compensation document: mapping to be validated
    READ_CUSTOMER_BALANCE = "read_customer_balance"
    READ_DOCUMENT = "read_document"


WRITE_CAPABILITIES = frozenset(
    {
        Capability.UPSERT_CUSTOMER,
        Capability.CREATE_SALES_INVOICE,
        Capability.RECORD_COLLECTION,
        Capability.RECORD_COST,
        Capability.RECORD_CLEARING,
    }
)


@dataclass(frozen=True)
class AlphaCustomer:
    external_code: str  # our stable code, e.g. Messaj Construction customer id
    name: str
    tax_id: str | None
    email: str | None
    phone: str | None
    address: str | None


@dataclass(frozen=True)
class AlphaInvoiceLine:
    item_code: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    vat_rate: Decimal


@dataclass(frozen=True)
class AlphaSalesInvoice:
    customer_external_code: str
    issue_date: date
    currency: str
    lines: tuple[AlphaInvoiceLine, ...]
    reference: str  # e.g. contract number


@dataclass(frozen=True)
class AlphaCollection:
    customer_external_code: str
    invoice_external_id: str | None
    amount: Decimal
    currency: str
    method: str  # CASH | BANK
    received_on: date
    reference: str


@dataclass(frozen=True)
class AlphaResult:
    external_id: str
    raw_status: str = "ok"


@dataclass(frozen=True)
class AlphaBalance:
    external_code: str
    balance: Decimal
    currency: str = "EUR"


class LookupState(StrEnum):
    FOUND = "FOUND"
    NOT_FOUND_VERIFIED = "NOT_FOUND_VERIFIED"  # authoritative search returned nothing
    INCONCLUSIVE = "INCONCLUSIVE"  # empty/partial READ: NOT proof of absence


@dataclass(frozen=True)
class Lookup:
    state: LookupState
    external_id: str | None = None


class AlphaError(Exception):
    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class AlphaAmbiguous(AlphaError):
    """Timeout / connection drop / unparseable reply: the remote outcome is unknown.

    For a WRITE this means the document may or may not exist in Alpha. It must be verified
    by READ before any new attempt; it is never retried blindly.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, retryable=False)


class UnsupportedOperation(AlphaError):
    def __init__(self, capability: Capability) -> None:
        super().__init__(f"{capability} not supported by the verified Alpha API", retryable=False)


class AlphaAdapter(Protocol):
    """Every call receives the outbox idempotency key; implementations must pass it on
    (header or reference field) or check for an existing document before writing."""

    def capabilities(self) -> frozenset[Capability]: ...

    def upsert_customer(self, c: AlphaCustomer, *, idempotency_key: str) -> AlphaResult: ...

    def create_sales_invoice(
        self, inv: AlphaSalesInvoice, *, idempotency_key: str
    ) -> AlphaResult: ...

    def record_collection(self, col: AlphaCollection, *, idempotency_key: str) -> AlphaResult: ...

    def get_customer_balance(self, external_code: str) -> AlphaBalance | None:
        """None = Alpha returned nothing; callers must NOT read that as 'zero' or 'absent'."""
        ...

    def find_document(self, reference: str) -> Lookup: ...
