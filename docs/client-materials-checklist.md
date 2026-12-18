# Client materials checklist (per project)

Send the materials to the MESSAJ CONSTRUCTION project team. Everything can then be imported through the Project Import Center without code changes. Formats and limits are in `architectural-file-formats.md`.

## A. Project information
- [ ] Project code (max 16 characters) and name in Albanian and English
- [ ] City, public address, latitude/longitude (decimal degrees)
- [ ] Construction status (planning / in sales / completed) and expected completion
- [ ] Public description in SQ and EN; amenities in SQ and EN
- [ ] Public project contact (if it may be published)
- [ ] Pricing visibility: show total price? show price per m²? show the map?

## B. Inventory (inventory XLSX template)
- [ ] Buildings, entrances and floors (level 0 = ground, negative = basement)
- [ ] Every unit:
  - [ ] unique code within the building;
  - [ ] property type and typology;
  - [ ] net, gross and contractual area (up to 2 decimals);
  - [ ] orientation;
  - [ ] currency;
  - [ ] pricing method (per m² or fixed) and listing price.
- [ ] Only AVAILABLE or BLOCKED units. Reserved or sold units, with their agreements and payments, go through the separate historical migration.

## C. Architectural drawings (from the architect)
- [ ] One facade render per building (and per elevation if several views are wanted): SVG preferred, or PNG/WebP ≥ 3000 px
- [ ] One floor plan per floor (per entrance if different): SVG preferred, plus the approved vector PDF
- [ ] One plan per apartment: SVG or PDF
- [ ] Original sources DWG/DXF (stored unchanged; no automatic conversion — SVG/PDF exports are required)
- [ ] Confirmation that the drawings contain no internal notes or confidential data
- [ ] File names following the conventions (or an `asset-mapping.csv` manifest)

## D. Marketing media
- [ ] Gallery images per project (the first one is the cover / social image)
- [ ] Video: MP4 (H.264) or an HTTPS link
- [ ] Usage rights for every image and video

## E. Contracts
- [ ] Approved DOCX templates: reservation, promise of sale, final sale, revocation, amendment, clearing (SQ and/or EN)
- [ ] Placeholders according to `contract-template-guide.md`
- [ ] Legal sign-off of each template version

## F. Supporting documentation
- [ ] Technical specifications (PDF)
- [ ] Permits and certificates that may be referenced (PDF, kept private)

## G. Accounting (Alpha)
- [ ] Alpha customer codes for existing customers (optional, for the customer statement)
- [ ] Alpha test environment and written authorization before any WRITE integration (currently disabled: `ALPHA_WRITE_ENABLED=false`)


## December 7 scope audit

Reuse onboarding-sample inventory XLSX, asset-mapping.csv and DOCX templates. Add a project workbook with legal company, project code, address, coordinates, hierarchy, locale and publication owner. Manifest extends filename/kind/building_code/entrance_code/floor_level/unit_code with company, project, source checksum, version and destination. Provide downloadable naming and SVG guides from architecture/architectural-asset-standard.md and a destination-specific checklist from architectural-upload-workflow.md. Historical workbooks need separate client, sale, reservation, payment, opening balance, clearing, revision and scan sheets with scoped source IDs, dates, amounts, currency, related IDs and control totals. Finance signs off a dry run against the physical catalog.
