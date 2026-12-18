# ruff: noqa: E501
"""Versioned DOCX contract templates: validation and placeholder rendering.

Placeholders are written in the document as ``{{ name }}`` (for example
``{{ unit.contract_area }}``). Only the names in ``PLACEHOLDERS`` are accepted; anything else
fails validation, so a typo can never silently produce an empty field in a contract.

Validation parses the parts with defusedxml (no DTD/entities), bounds the archive, and
rejects macro-enabled documents. Rendering edits only the text of paragraphs that contain
placeholders, directly in the original XML, so all other formatting, namespaces and parts
are preserved byte for byte. PDF reference documents are not templates.
"""

from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape, unescape

from defusedxml.ElementTree import fromstring

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_ENTRIES = 300
MAX_UNCOMPRESSED = 50 * 1024 * 1024
TOKEN = re.compile(r"\{\{\s*([a-z_]+(?:\.[a-z_0-9]+)*)\s*\}\}")
PLACEHOLDERS: dict[str, str] = {
    "company.name": "Company name",
    "customer.full_name": "Customer full name",
    "customer.id_number": "Customer personal / company ID",
    "customer.address": "Customer address",
    "customer.phone": "Customer phone",
    "customer.email": "Customer e-mail",
    "project.name": "Project name",
    "project.address": "Project address",
    "building.code": "Building code",
    "entrance.code": "Entrance code",
    "floor.level": "Floor level",
    "unit.code": "Unit code",
    "unit.type": "Property type",
    "unit.gross_area": "Gross area (m²)",
    "unit.contract_area": "Contractual area (m²)",
    "agreement.price_per_m2": "Negotiated price per m²",
    "agreement.total": "Total agreement value",
    "agreement.currency": "Currency",
    "agreement.payment_method": "Agreed payment method",
    "agreement.installments": "Installment schedule (one line per installment)",
    "contract.number": "Contract number",
    "contract.type": "Contract type",
    "contract.rep": "Repertoire number (Rep.)",
    "contract.kol": "Collection number (Kol.)",
    "contract.date": "Contract date",
    "contract.notary": "Notary name",
}
PARTS = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")


class TemplateError(ValueError):
    pass


def _zip(data: bytes) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise TemplateError("not_docx") from exc
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise TemplateError("archive_limits")
    names = {i.filename for i in infos}
    if "word/document.xml" not in names:
        raise TemplateError("not_docx")
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise TemplateError("macros")
    ctypes = zf.read("[Content_Types].xml") if "[Content_Types].xml" in names else b""
    if b"macroEnabled" in ctypes:
        raise TemplateError("macros")
    return zf


def _paragraph_texts(xml: bytes) -> list[str]:
    root = fromstring(xml, forbid_dtd=True)
    return ["".join(t.text or "" for t in p.iter(W + "t")) for p in root.iter(W + "p")]


def inspect(data: bytes) -> tuple[list[str], list[str]]:
    """(placeholders used, unknown placeholders). Raises TemplateError if not a safe DOCX."""
    zf = _zip(data)
    used: list[str] = []
    stray = False
    for name in zf.namelist():
        if not PARTS.match(name):
            continue
        for text in _paragraph_texts(zf.read(name)):
            used += TOKEN.findall(text)
            if TOKEN.sub("", text).count("{{") or TOKEN.sub("", text).count("}}"):
                stray = True
    unknown = sorted({u for u in used if u not in PLACEHOLDERS})
    if stray:
        unknown.append("{{ … }}")
    return sorted(set(used)), unknown


_P = re.compile(rb"<w:p[ >].*?</w:p>", re.S)
_T = re.compile(rb"(<w:t(?: [^>]*)?>)(.*?)(</w:t>)", re.S)


def _render_part(xml: bytes, values: dict[str, str]) -> bytes:
    def para(m: re.Match[bytes]) -> bytes:
        block = m.group(0)
        runs = list(_T.finditer(block))
        text = "".join(unescape(r.group(2).decode("utf-8")) for r in runs)
        if "{{" not in text:
            return block
        new = TOKEN.sub(lambda t: values.get(t.group(1), ""), text)
        out, last = [], 0
        for i, r in enumerate(runs):
            out.append(block[last : r.start()])
            opening = r.group(1)
            if i == 0:
                if b"xml:space" not in opening:
                    opening = opening[:-1] + b' xml:space="preserve">'
                out.append(opening + escape(new).encode("utf-8") + r.group(3))
            else:
                out.append(r.group(1) + r.group(3))
            last = r.end()
        out.append(block[last:])
        return b"".join(out)

    return _P.sub(para, xml)


def render(data: bytes, values: dict[str, str]) -> bytes:
    zf = _zip(data)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in zf.infolist():
            body = zf.read(info.filename)
            if PARTS.match(info.filename):
                body = _render_part(body, values)
            z.writestr(info, body)
    return out.getvalue()


def sample_docx(title: str, body_lines: list[str]) -> bytes:
    """A minimal, valid DOCX (used for the fictional onboarding package and tests)."""
    paras = "".join(
        f'<w:p><w:r>{"<w:rPr><w:b/></w:rPr>" if i == 0 else ""}<w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>'
        for i, line in enumerate([title, *body_lines])
    )
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>",
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>",
        "word/document.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paras}</w:body></w:document>",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, body)
    return out.getvalue()


def text_of(data: bytes) -> str:
    zf = _zip(data)
    return "\n".join(_paragraph_texts(zf.read("word/document.xml")))
