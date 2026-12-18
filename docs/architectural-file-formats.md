# Supported file formats and limits

Verified on 6 December 2026 with automated tests (`apps/api/tests/test_onboarding.py`, `apps/web/e2e/onboarding-v8.spec.ts`). Formats not listed here are not supported. "Tested" means a test uploads that format and checks the result.

| Purpose | Format | How it is handled | Limit (default) | Tested |
|---|---|---|---|---|
| Facade render | PNG, JPEG, WebP | Re-encoded by Pillow (metadata stripped), max 24 megapixels | 25 MB | yes (PNG via gallery, SVG via e2e) |
| Facade render | SVG | Sanitized: allow-list of elements/attributes, no scripts, no `url(...)`, no external references, no DTD/entities | 25 MB | yes |
| Gallery image | PNG, JPEG, WebP, SVG | As above; the first published gallery image is the project cover and social image | 15 MB | yes |
| Floor plan | SVG (preferred), PNG, JPEG, WebP | As above; polygons are drawn over it in the editor | 15 MB | yes |
| Floor plan | PDF | Scanned, then the first page is rendered (pypdfium2) and **cropped to the drawing** (title and blank paper left out) as WebP, max 20 MP | 15 MB | yes |
| Apartment plan | SVG, PNG, JPEG, WebP | As above | 10 MB | yes |
| Apartment plan | PDF (e.g. a sales-album page) | Scanned, then the **whole first page with its photos** is rendered as WebP (about 1800×2600 px). The original PDF is kept privately as the key-plan source for automatic polygons | 10 MB | yes |
| Original plan / technical document | PDF | Scanned (EICAR, JavaScript, launch actions, embedded files, truncation); stored unchanged; never public except as the approved original PDF of a published plan | 50 MB | yes |
| Architectural source | DWG (`AC10xx` signature), DXF (ASCII or binary) | Stored byte-for-byte as a source document. **Not rendered and not converted** (see below) | 100 MB | yes (DWG, wrong signature rejected) |
| Video | MP4 with H.264 / AV1 / VP9 / HEVC codec tag | Stored unchanged; served only when published | 150 MB | yes (codec missing → rejected) |
| Video | HTTPS URL | Entered in the project CMS (`video_url`) | — | yes |
| Inventory | XLSX (plain workbook, no macros), CSV (UTF-8, `,` or `;`) | Parsed without extraction to disk; max 200 archive entries, 60 MB uncompressed, 20 000 rows | 10 MB | yes |
| Asset mapping manifest | CSV, XLSX (`Asset Mapping` sheet) | Suggestions only; nothing is published by name | 10 MB | yes |
| Contract template | DOCX (no macros) | Placeholders validated against the supported list | 10 MB | yes |
| Contract reference | PDF | Accepted as a document, **not** as a template | 15 MB | yes (rejected as template) |
| Signed contract / scan | PDF, JPEG, PNG | Existing document workflow: quarantine → scan → available; private by default | 15 MB | yes |

All limits are configuration (`ASSET_MAX_BYTES`, `IMPORT_MAX_BYTES`, `IMPORT_MAX_ROWS`, `TEMPLATE_MAX_BYTES`, `DOCUMENT_MAX_BYTES`). Files are read into memory for validation, so keep them bounded.

## Why an SVG with photos is refused

An SVG is XML the browser executes, not a plain picture. The sanitizer keeps only vector elements (paths, shapes, text) and refuses `<image>`: it can load external addresses (tracking, requests to internal servers) or hide another SVG with a script inside a "photo". A plan with photos is therefore uploaded as **PDF** (rendered to an image by Messaj Construction) or as PNG/JPEG/WebP; all raster images are decoded and re-encoded by Pillow before storage.

## Sales album → unit polygons

Each page of a sales album has a key plan of the floor ("Pozicionimi i AP. në planimetri") with every apartment as a vector outline and a label `AP_01`, `AP_02` … Messaj Construction reads it (`apps/api/app/modules/design/album.py`), stretches it over the floor plan's drawing and proposes one polygon per unit: label `AP_11` → the unit of that floor whose code ends in 11 (`Q2/K4A11`); when two units share the number, the floor's usual code pattern wins (`K1A1` before `HK1A1`). Neighbouring outlines are trimmed so they never overlap. Proposals are never published by themselves.

- In the floor-plan editor: **Propose from album** (preview, then add to the draft).
- In the Import Center → Assets: **Generate polygons for all floors** (saved on drafts, report per floor) and **Publish complete floors** (only floors where every unit has a valid polygon).
- In the Import Center → Assets: **Upload a floor from the album** (one floor, no manifest). Each page's own apartment is read from its title and footer ("PLANIMETRIA E AP. 30__1+1__KATI +3", "Ap__30_ _KATI +3"), leaving out the key plan's labels; the floor written there ("KATI +3") must be the chosen floor, unless the person overrides it. A multi-page album is split into one-page PDFs.
- Source: a PDF attachment of a unit on that floor, or a unit plan uploaded as PDF (its original is kept). Labels must be real text (not outlined curves).

## CAD conversion (DWG/DXF)

No CAD converter is bundled, and none has been verified for MESSAJ CONSTRUCTION. `CAD_CONVERTER=none` is the only supported value. An uploaded DWG/DXF:

- is kept unchanged as the source document (`architecture-source/` storage namespace);
- shows the processing status **"Source kept — no CAD conversion available"**;
- can never be published.

Please also provide an SVG or PDF export of each drawing (see `client-materials-checklist.md`). The exported file can reference its source through `source_asset_id`.

Converters that could be evaluated later (not tested, licensing to be checked): ODA File Converter (free with registration, proprietary licence), LibreDWG (GPLv3), Teigha / ODA SDK (commercial). The system will not report a conversion as successful until a converter has been integrated and verified with MESSAJ CONSTRUCTION's real files.

## Exporting drawings from CAD applications

1. Export one sheet per drawing: one facade per elevation; one floor plan per floor (per entrance if the plan differs); one plan per apartment.
2. **SVG (preferred):** AutoCAD → `EXPORTSVG` or "Plot to SVG"; ArchiCAD/Revit → "Save as SVG". Use vector output, set the page to the drawing extents, and include text as text (not outlines).
3. **PDF:** vector PDF (not scanned), drawing extents, no layers with confidential notes.
4. **Raster (PNG/WebP):** at least 3000 px on the long side, white background, no cropping.
5. Keep the same view and dimensions for all versions of a drawing. A new export with different dimensions starts with **empty polygons**; they must be redrawn and approved again.
6. Name files according to the conventions in `project-import-guide.md` so the Import Center can suggest the mapping.
7. Do not add measurements that are not in the architect's drawing. Staging illustrations in the demo have no dimensions and say "not to scale".
