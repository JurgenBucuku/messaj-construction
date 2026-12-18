# ADR 0001 — Dependency-free XLSX, PDF and DOCX handling

**Status:** accepted (6 December 2026)

**Context.** Onboarding needs four document capabilities:
- reading and writing XLSX;
- generating PDF plans from SVG and raster drawings;
- validating and filling DOCX templates.

The codebase already writes XLSX and tabular PDF without third-party libraries. Typical libraries (openpyxl, reportlab/svglib, python-docx, cairo) would add dependencies and native code. They would also widen the parsing attack surface for untrusted uploads.

**Decision.** Small, bounded implementations on top of the standard library, defusedxml and Pillow:
- **XLSX reader:** reads only the workbook parts, never extracts to disk, and limits entries, uncompressed size and rows.
- **SVG→PDF:** a vector converter for exactly the SVG vocabulary the upload sanitizer accepts. It raises `UnsupportedDrawing` instead of producing a wrong PDF.
- **DOCX:** parts are validated with defusedxml; placeholders are filled by editing only the affected paragraphs in the original XML, so formatting and namespaces are preserved.

**Consequences.**
- No new dependencies; the attack surface is limited to defusedxml and Pillow.
- Drawings outside the sanitized vocabulary cannot be converted; an original PDF is required for them.
- Complex Word features inside placeholder paragraphs take the format of the paragraph's first run.
