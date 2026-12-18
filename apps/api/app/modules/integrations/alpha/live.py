"""Live AlphaWeb adapter - deliberately inert until the API contract is verified.

Credentials are read from server-side settings only and never leave the backend. Every
operation whose request/response schema has not been confirmed against an Alpha TEST
company raises UnsupportedOperation, so the dispatcher marks it SKIPPED instead of
guessing a payload. `ping` only checks HTTPS reachability of the base URL.
"""

import ssl
import urllib.error
import urllib.request

from app.core.config import get_settings
from app.modules.integrations.alpha.adapter import (
    AlphaBalance,
    AlphaCollection,
    AlphaCustomer,
    AlphaResult,
    AlphaSalesInvoice,
    Capability,
    Lookup,
    UnsupportedOperation,
)


class LiveAlphaAdapter:
    def capabilities(self) -> frozenset[Capability]:
        return frozenset()  # nothing verified yet

    def ping(self) -> str:
        s = get_settings()
        if not s.alpha_base_url:
            return "not configured"
        req = urllib.request.Request(s.alpha_base_url, method="GET")  # noqa: S310 - https enforced
        try:
            with urllib.request.urlopen(  # noqa: S310
                req, timeout=s.alpha_timeout_seconds, context=ssl.create_default_context()
            ) as resp:
                return f"reachable (HTTP {resp.status})"
        except urllib.error.HTTPError as exc:
            return f"reachable (HTTP {exc.code})"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return f"unreachable: {exc}"[:200]

    def upsert_customer(self, c: AlphaCustomer, *, idempotency_key: str) -> AlphaResult:
        raise UnsupportedOperation(Capability.UPSERT_CUSTOMER)

    def create_sales_invoice(self, inv: AlphaSalesInvoice, *, idempotency_key: str) -> AlphaResult:
        raise UnsupportedOperation(Capability.CREATE_SALES_INVOICE)

    def record_collection(self, col: AlphaCollection, *, idempotency_key: str) -> AlphaResult:
        raise UnsupportedOperation(Capability.RECORD_COLLECTION)

    def get_customer_balance(self, external_code: str) -> AlphaBalance | None:
        raise UnsupportedOperation(Capability.READ_CUSTOMER_BALANCE)

    def find_document(self, reference: str) -> Lookup:
        raise UnsupportedOperation(Capability.READ_DOCUMENT)
