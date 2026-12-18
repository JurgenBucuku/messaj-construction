# XML part strings are long by nature.
# ruff: noqa: E501
"""Minimal, dependency-free XLSX reading and writing for the Project Import Center.

Reading is bounded (entry count, uncompressed size, rows) and uses defusedxml; the archive
is never extracted to disk and only the workbook parts are read, so archive tricks (path
traversal, zip bombs, external entities) have no effect. Cell values are returned as the
exact text stored in the file, so decimal precision is preserved.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from xml.sax.saxutils import escape

from defusedxml.ElementTree import fromstring

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MAX_ENTRIES = 200
MAX_UNCOMPRESSED = 60 * 1024 * 1024

Rows = list[list[str]]


class WorkbookError(ValueError):
    pass


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref)
    n = 0
    for ch in letters[0] if letters else "A":
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(data: bytes, max_rows: int) -> dict[str, Rows]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise WorkbookError("not a zip") from exc
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise WorkbookError("archive limits")
    names = {i.filename for i in infos}
    if "xl/workbook.xml" not in names or any(n.lower().endswith("vbaproject.bin") for n in names):
        raise WorkbookError("not a plain workbook")

    def xml(name: str):  # type: ignore[no-untyped-def]
        return fromstring(zf.read(name), forbid_dtd=True)

    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for si in xml("xl/sharedStrings.xml").iter(NS + "si"):
            shared.append("".join(t.text or "" for t in si.iter(NS + "t")))
    rels = {}
    if "xl/_rels/workbook.xml.rels" in names:
        for r in xml("xl/_rels/workbook.xml.rels"):
            rels[r.attrib.get("Id")] = r.attrib.get("Target", "")
    out: dict[str, Rows] = {}
    total = 0
    for sheet in xml("xl/workbook.xml").iter(NS + "sheet"):
        target = rels.get(sheet.attrib.get(REL + "id"), "")
        path = "xl/" + target.lstrip("/").removeprefix("xl/")
        if path not in names:
            continue
        rows: Rows = []
        for row in xml(path).iter(NS + "row"):
            cells: dict[int, str] = {}
            for c in row.iter(NS + "c"):
                t = c.attrib.get("t", "n")
                v = c.find(NS + "v")
                if t == "s" and v is not None and v.text is not None:
                    text = shared[int(v.text)]
                elif t == "inlineStr":
                    text = "".join(x.text or "" for x in c.iter(NS + "t"))
                elif t == "b" and v is not None:
                    text = "TRUE" if v.text == "1" else "FALSE"
                else:
                    text = v.text if v is not None and v.text is not None else ""
                cells[_col_index(c.attrib.get("r", "A1"))] = text.strip()
            if cells:
                width = max(cells) + 1
                rows.append([cells.get(i, "") for i in range(width)])
            total += 1
            if total > max_rows:
                raise WorkbookError("too many rows")
        out[sheet.attrib.get("name", "")] = rows
    return out


def read_csv(data: bytes, max_rows: int) -> Rows:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise WorkbookError("csv encoding") from exc
    dialect = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=dialect)]
    if len(rows) > max_rows:
        raise WorkbookError("too many rows")
    return [r for r in rows if any(r)]


# ---------------------------------------------------------------------------- writing
def _ref(col: int, row: int) -> str:
    s, n = "", col + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return f"{s}{row}"


def write_xlsx(sheets: list[tuple[str, Rows, list[int]]]) -> bytes:
    """sheets: (name, rows, header row indexes rendered bold). Strings only (inline)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(len(sheets))
            )
            + "</Types>",
        )
        z.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        z.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(
                f'<sheet name="{escape(name)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                for i, (name, _r, _h) in enumerate(sheets)
            )
            + "</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                for i in range(len(sheets))
            )
            + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>",
        )
        z.writestr(
            "xl/styles.xml",
            '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>'
            '<font><i/><sz val="10"/><color rgb="FF666666"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FFE3EFE9"/></patternFill></fill></fills>'
            '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
            '<cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf fontId="2" applyFont="1"/></cellXfs>'
            "</styleSheet>",
        )
        for i, (_name, rows, headers) in enumerate(sheets):
            widths = [
                max((len(r[c]) if c < len(r) else 0) for r in rows)
                for c in range(max((len(r) for r in rows), default=0))
            ]
            cols = "".join(
                f'<col min="{c + 1}" max="{c + 1}" width="{min(60, max(10, w + 2))}" customWidth="1"/>'
                for c, w in enumerate(widths)
            )
            body = []
            for r, row in enumerate(rows, start=1):
                # header rows bold; rows starting with "#" are descriptions (skipped on import)
                style = 1 if (r - 1) in headers else 2 if row and row[0].startswith("#") else 0
                cells = "".join(
                    f'<c r="{_ref(c, r)}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{escape(v)}</t></is></c>'
                    for c, v in enumerate(row)
                    if v != ""
                )
                body.append(f'<row r="{r}">{cells}</row>')
            z.writestr(
                f"xl/worksheets/sheet{i + 1}.xml",
                '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                + (f"<cols>{cols}</cols>" if cols else "")
                + "<sheetData>"
                + "".join(body)
                + "</sheetData></worksheet>",
            )
    return buf.getvalue()
