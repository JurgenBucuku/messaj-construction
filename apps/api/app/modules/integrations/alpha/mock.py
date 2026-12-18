"""Deterministic mock Alpha provider for development, tests and STAGING.

Never talks to Alpha. External ids are derived from the idempotency key (sha256), so the
same outbox row always maps to the same mock document, across processes and restarts.
Balances come from a ledger the caller passes in (built from Messaj Construction data) with fictional,
deterministic differences for some customers, so reconciliation screens can be exercised.
Everything it returns is labelled MOCK.
"""

import hashlib
from decimal import Decimal

from app.modules.integrations.alpha.adapter import (
    AlphaAmbiguous,
    AlphaBalance,
    AlphaCollection,
    AlphaCustomer,
    AlphaResult,
    AlphaSalesInvoice,
    Capability,
    Lookup,
    LookupState,
)

DEFAULT_CAPS = frozenset(
    {
        Capability.UPSERT_CUSTOMER,
        Capability.CREATE_SALES_INVOICE,
        Capability.RECORD_COLLECTION,
        Capability.READ_CUSTOMER_BALANCE,
        Capability.READ_DOCUMENT,
    }
)


def mock_id(prefix: str, key: str) -> str:
    return f"MOCK-{prefix}-{hashlib.sha256(key.encode()).hexdigest()[:10].upper()}"


def mock_difference(external_code: str) -> Decimal:
    """Fictional reconciliation difference: about 1 customer in 5 differs."""
    h = int(hashlib.sha256(external_code.encode()).hexdigest(), 16)
    if h % 5 != 0:
        return Decimal(0)
    return Decimal((h // 5) % 4000 + 250).quantize(Decimal("1")) * (1 if h % 2 else -1)


class MockAlphaAdapter:
    def __init__(
        self,
        capabilities: frozenset[Capability] | None = None,
        ledger: dict[str, Decimal] | None = None,
        ambiguous_keys: set[str] | None = None,
    ) -> None:
        self._caps = capabilities or DEFAULT_CAPS
        self.ledger = ledger or {}
        # Test hook: these idempotency keys time out AFTER the remote stored the document.
        self.ambiguous_keys = ambiguous_keys or set()
        self.sent: dict[str, AlphaResult] = {}  # idempotency_key -> result
        self.write_calls = 0

    def capabilities(self) -> frozenset[Capability]:
        return self._caps

    def _store(self, prefix: str, key: str) -> AlphaResult:
        self.write_calls += 1
        # Idempotent: the same key always returns the same document, never a duplicate.
        result = self.sent.setdefault(key, AlphaResult(external_id=mock_id(prefix, key)))
        if key in self.ambiguous_keys:
            self.ambiguous_keys.discard(key)
            raise AlphaAmbiguous("mock timeout after the remote accepted the request")
        return result

    def upsert_customer(self, c: AlphaCustomer, *, idempotency_key: str) -> AlphaResult:
        return self._store("CUS", idempotency_key)

    def create_sales_invoice(self, inv: AlphaSalesInvoice, *, idempotency_key: str) -> AlphaResult:
        return self._store("INV", idempotency_key)

    def record_collection(self, col: AlphaCollection, *, idempotency_key: str) -> AlphaResult:
        return self._store("COL", idempotency_key)

    def get_customer_balance(self, external_code: str) -> AlphaBalance | None:
        if external_code not in self.ledger:
            return None
        return AlphaBalance(
            external_code, self.ledger[external_code] + mock_difference(external_code)
        )

    def find_document(self, reference: str) -> Lookup:
        hit = self.sent.get(reference)
        if hit is not None:
            return Lookup(LookupState.FOUND, hit.external_id)
        # The mock keeps a complete in-memory index of its own writes, so its search is
        # authoritative for documents written in this process only.
        return Lookup(LookupState.NOT_FOUND_VERIFIED)
