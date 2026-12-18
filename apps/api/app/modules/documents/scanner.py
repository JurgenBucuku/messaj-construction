"""Upload validation and malware scanning for documents (FR-024).

Every upload is validated on the server (never trust the browser's MIME type):
  * size limit (DOCUMENT_MAX_BYTES)
  * the content signature must be PDF, JPEG or PNG and match the declared type
  * scan: `clamav` streams the file to clamd (INSTREAM); `basic` rejects the EICAR test
    signature, active PDF content (JavaScript / launch actions) and truncated files.
`basic` is a safety net for development and staging; production should run `clamav`.
"""

import socket
import struct
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.errors import DomainError

SIGNATURES = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}
EXTENSIONS = {"application/pdf": (".pdf",), "image/jpeg": (".jpg", ".jpeg"), "image/png": (".png",)}
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


@dataclass(frozen=True)
class ScanResult:
    clean: bool
    detail: str


def sniff(data: bytes, filename: str) -> str:
    """Return the real MIME type, or raise if the file is not an accepted format."""
    if len(data) > get_settings().document_max_bytes:
        raise DomainError("document.too_large", 413)
    if not data:
        raise DomainError("document.invalid_type", 415)
    for mime, sigs in SIGNATURES.items():
        if any(data.startswith(sig) for sig in sigs):
            if not filename.lower().endswith(EXTENSIONS[mime]):
                raise DomainError("document.invalid_type", 415)
            return mime
    raise DomainError("document.invalid_type", 415)


def _basic(data: bytes, mime: str) -> ScanResult:
    if EICAR in data:
        return ScanResult(False, "EICAR test signature")
    if mime == "application/pdf":
        if b"%%EOF" not in data[-2048:]:
            return ScanResult(False, "truncated PDF")
        lowered = data.lower()
        for marker in (b"/javascript", b"/launch", b"/embeddedfile"):
            if marker in lowered:
                return ScanResult(False, f"active PDF content {marker.decode()}")
    if mime == "image/jpeg" and not data.rstrip(b"\x00").endswith(b"\xff\xd9"):
        return ScanResult(False, "truncated JPEG")
    if mime == "image/png" and b"IEND" not in data[-32:]:
        return ScanResult(False, "truncated PNG")
    return ScanResult(True, "basic: clean")


def _clamav(data: bytes) -> ScanResult:
    s = get_settings()
    if not s.clamav_host:
        raise DomainError("document.scanner_unavailable", 503)
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 8192):
                chunk = data[i : i + 8192]
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = sock.recv(4096).decode(errors="replace").strip("\0 \n")
    except OSError as exc:
        raise DomainError("document.scanner_unavailable", 503) from exc
    return ScanResult(reply.endswith("OK") and "FOUND" not in reply, f"clamav: {reply[:150]}")


def scan(data: bytes, mime: str) -> ScanResult:
    if get_settings().document_scanner == "clamav":
        return _clamav(data)
    return _basic(data, mime)
