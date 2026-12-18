"""Dependency-free report exporters: XLSX (Office Open XML) and PDF (tabular, A4 landscape).

Both render exactly the rows and totals the Reports Center shows on screen for the same
filters, so exported totals always match the preview.
"""

import io
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from xml.sax.saxutils import escape

# --------------------------------------------------------------------------- XLSX


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref: str, value: Any, style: int) -> str:
    if value is None or value == "":
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(value, bool):
        value = "✓" if value else ""
    if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style if style else 2}"><v>{value}</v></c>'
    if isinstance(value, datetime | date):
        value = value.isoformat()[:10]
    text = escape(str(value)).replace("\n", "&#10;")
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def to_xlsx(
    title: str,
    subtitle: str,
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    totals: dict[str, Any] | None,
) -> bytes:
    keys = [c["key"] for c in columns]
    lines = [
        f'<row r="1">{_cell("A1", title, 3)}</row>',
        f'<row r="2">{_cell("A2", subtitle, 0)}</row>',
        '<row r="4">'
        + "".join(_cell(f"{_col(i)}4", c["label"], 1) for i, c in enumerate(columns))
        + "</row>",
    ]
    r = 5
    for row in rows:
        lines.append(
            f'<row r="{r}">'
            + "".join(_cell(f"{_col(i)}{r}", row.get(k), 0) for i, k in enumerate(keys))
            + "</row>"
        )
        r += 1
    if totals:
        lines.append(
            f'<row r="{r}">'
            + "".join(_cell(f"{_col(i)}{r}", totals.get(k), 4) for i, k in enumerate(keys))
            + "</row>"
        )
    widths = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{min(max(len(str(c["label"])) + 4, 12), 40)}" '
        'customWidth="1"/>'
        for i, c in enumerate(columns)
    )
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="4" topLeftCell="A5" '
        'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        f"<cols>{widths}</cols><sheetData>{''.join(lines)}</sheetData></worksheet>"
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00"/></numFmts>'
        '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="14"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE6F4F1"/></patternFill></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="5"><xf/>'
        '<xf fontId="1" fillId="2" applyFont="1" applyFill="1"/>'
        '<xf numFmtId="164" applyNumberFormat="1"/>'
        '<xf fontId="2" applyFont="1"/>'
        '<xf numFmtId="164" fontId="1" fillId="2" applyNumberFormat="1" applyFont="1" applyFill="1"/>'
        "</cellXfs></styleSheet>"
    )
    sheet_name = escape(title[:31].replace("/", "-"))
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": sheet,
        "xl/styles.xml": styles,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


# --------------------------------------------------------------------------- PDF


def _pdf_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "x" if value else ""
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if isinstance(value, datetime | date):
        return value.isoformat()[:10]
    return str(value)


def _esc(s: str) -> bytes:
    # WinAnsi (cp1252) covers Albanian ë/ç and the euro sign.
    raw = s.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _fit(text: str, width: float, size: float) -> str:
    max_chars = max(int(width / (size * 0.5)), 3)
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def to_pdf(
    title: str,
    subtitle: str,
    columns: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    totals: dict[str, Any] | None,
) -> bytes:
    """Simple vector table PDF (Helvetica), repeated header row, page numbers."""
    page_w, page_h, margin = 842.0, 595.0, 36.0
    size, row_h = 7.5, 13.0
    usable = page_w - 2 * margin
    weights = [max(min(len(str(c["label"])), 24), 6) for c in columns]
    total_w = sum(weights)
    widths = [usable * w / total_w for w in weights]
    keys = [c["key"] for c in columns]
    numeric = [c.get("type") in ("money", "number", "area", "pct") for c in columns]

    def header_ops(y: float) -> list[bytes]:
        ops = [b"0.90 0.96 0.95 rg", f"{margin} {y - 3} {usable} {row_h} re f".encode(), b"0 g"]
        x = margin
        for w, c in zip(widths, columns, strict=True):
            ops.append(
                b"BT /F2 %.1f Tf %.2f %.2f Td (%s) Tj ET"
                % (size, x + 2, y, _esc(_fit(str(c["label"]), w - 4, size)))
            )
            x += w
        return ops

    def row_ops(y: float, row: dict[str, Any], bold: bool = False) -> list[bytes]:
        ops: list[bytes] = []
        x = margin
        font = b"/F2" if bold else b"/F1"
        for w, k, num in zip(widths, keys, numeric, strict=True):
            text = _fit(_pdf_text(row.get(k)), w - 4, size)
            tx = x + w - 2 - len(text) * size * 0.5 if num else x + 2
            ops.append(b"BT %s %.1f Tf %.2f %.2f Td (%s) Tj ET" % (font, size, tx, y, _esc(text)))
            x += w
        ops.append(
            b"0.85 G 0.3 w %.2f %.2f m %.2f %.2f l S 0 G" % (margin, y - 4, margin + usable, y - 4)
        )
        return ops

    pages: list[list[bytes]] = []
    ops: list[bytes] = []
    y = 0.0

    def new_page() -> None:
        nonlocal ops, y
        ops = []
        pages.append(ops)
        top = page_h - margin
        ops.append(b"BT /F2 14 Tf %.2f %.2f Td (%s) Tj ET" % (margin, top - 6, _esc(title)))
        ops.append(b"BT /F1 8 Tf %.2f %.2f Td (%s) Tj ET" % (margin, top - 20, _esc(subtitle)))
        y = top - 44
        ops.extend(header_ops(y))
        y -= row_h + 2

    new_page()
    all_rows = [(r, False) for r in rows] + ([(totals, True)] if totals else [])
    for row, bold in all_rows:
        if y < margin + row_h:
            new_page()
        ops.extend(row_ops(y, row, bold))
        y -= row_h

    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font1 = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    font2 = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    pages_id = len(objects) + 1 + 2 * len(pages) + 1  # placeholder computed below
    page_ids: list[int] = []
    for n, page_ops in enumerate(pages, start=1):
        footer = b"BT /F1 7 Tf %.2f %.2f Td (%s) Tj ET" % (
            page_w - margin - 40,
            margin - 16,
            _esc(f"{n} / {len(pages)}"),
        )
        stream = b"\n".join([*page_ops, footer])
        content_id = add(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        page_ids.append(
            add(
                b"<< /Type /Page /Parent PAGES 0 R /MediaBox [0 0 %d %d] "
                b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                % (int(page_w), int(page_h), font1, font2, content_id)
            )
        )
    pages_id = add(
        b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (b" ".join(b"%d 0 R" % p for p in page_ids), len(page_ids))
    )
    catalog = add(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
    objects = [o.replace(b"PAGES 0 R", b"%d 0 R" % pages_id) for o in objects]

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (i, obj))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(
        b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, catalog, xref)
    )
    return out.getvalue()
