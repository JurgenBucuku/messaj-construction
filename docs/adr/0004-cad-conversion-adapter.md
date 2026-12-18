# ADR 0004 — CAD (DWG/DXF) handling without an unverified converter

**Status:** accepted

**Context.** MESSAJ CONSTRUCTION may deliver DWG/DXF sources. No converter has been licensed or verified with MESSAJ CONSTRUCTION's files. Reporting a conversion as successful without verification would be misleading, and could alter geometry.

**Decision.**
- DWG/DXF are accepted as source documents: signature-checked, scanned, and stored byte-for-byte in the `architecture-source/` namespace.
- They are never published, and get `processing_status = CONVERSION_UNAVAILABLE`.
- `CAD_CONVERTER` only allows `none`.
- Web derivatives (SVG/PDF/PNG) are uploaded separately and may reference their source through `source_asset_id`.

**Consequences.** The client must export SVG/PDF from the CAD application (see `architectural-file-formats.md`). A converter can be added later behind the same setting, once verified.
