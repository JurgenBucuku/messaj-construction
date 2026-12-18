# Project Import Center — guide

**ERP → Projects → Import Center** (`/projects/import`). Onboarding a project requires no code changes.

| Who | Can do |
|---|---|
| Administrator, Sales Manager | Import inventory, upload assets, publish, manage the CMS. Administrators also manage contract templates. |
| Architect | Upload architectural files, draw and map polygons, and **publish own photos and plans in one step** ("Publish now"). Technical documents still go to review. Cannot import inventory and sees no financial data. |
| Others | Read readiness and import history. |

## 1. Inventory workbook (Upload → Validate → Map → Preview → Confirm → Publish)

1. **Get the template.** Download **Template (XLSX)**, or **Fictional sample workbook** for an example. Sheets: `Instructions`, `Projects`, `Buildings`, `Entrances`, `Floors`, `Units`, `Asset Mapping`. Row 1 holds the column names; rows starting with `#` are descriptions and are ignored; `*` marks required columns.
2. **Upload.** Drop the XLSX/CSV file (a CSV contains the `Units` columns only). This runs a **dry run**: nothing is written yet.
3. **Check the preview:**
   - counts per entity: create / update / unchanged;
   - row-level errors and warnings, translated;
   - the unit mapping;
   - a downloadable CSV validation report.
4. **Confirm.** The import is validated again against the current inventory and written in **one transaction**. Use **Cancel** to discard it safely.
5. **Publish.** New projects are created **unpublished**. Publish them from the project's "Public website" form when they are ready.

**Floor names on re-import:** if a floor already exists and the `Floors` sheet gives `label_sq`/`label_en`, the floor is renamed to match the workbook (shown as an update in the preview). A blank label keeps the current name. Floor levels never change.

**Re-import:** an applied or cancelled batch has a **Re-import** button (preview and history tabs) that validates its stored file again as a new batch against the current inventory. Rows already imported are reported unchanged, so repeating a file is safe.

### Validation rules

- **Decimals:** up to 2 places (coordinates up to 6). A value with more places is an error; it is never rounded silently. A price per m² × area that needs rounding to cents produces a warning.
- **Relationships:** building → project, entrance → building, and floor → building must exist in the workbook or in the ERP.
- **Duplicates:** codes are unique within their scope (project / building).
- **New unit statuses:** `AVAILABLE` or `BLOCKED` only. `RESERVED`, `CONTRACTED`, `SOLD` and `CLEARING` require the separate, validated historical migration. An import never creates sales, contracts or payments.
- **Locked units:** existing units that are reserved, contracted, sold or in clearing cannot be changed by an import. The status of existing units is never changed by an import.
- **Idempotency:** importing the same workbook again reports every row as "unchanged" and creates nothing. The preview notes when the same file was already applied.
- **Nothing is ever deleted:** units missing from the workbook stay as they are.
- **No Alpha writes:** imports never trigger Alpha accounting writes.

## 1b. Manual creation (step by step)

Everything the workbook does can also be done one record at a time from the back-office, with the **same validation** (ADR 0014): both paths call `apps/api/app/modules/catalog/structure.py`.

| Who | Can do |
|---|---|
| Administrator, Sales Manager (`projects:write`) | Create and edit projects, buildings, entrances and floors; archive/restore them; read the project history. |
| Administrator, Sales Manager (`units:write`) | Create and edit units; archive/restore units; merge units and split a merged unit. |
| Others | Read only. Agents, finance, architects, engineers, site architects and viewers get 403. |

1. **New project:** **Projects → New project**. Fields of the `Projects` sheet: code, name sq/en, city, address, latitude/longitude, status. The project is created **unpublished** (draft) and the structure page opens.
2. **Structure page:** **Project → Structure** (`/projects/{id}/structure`):
   - **Add building** (code, name sq/en). Missing names default to `Objekti X` / `Building X`, as in the import.
   - **Add entrance** (code) and **Add floor** (level, label sq/en; default `Kati N` / `Floor N`).
   - **Add unit** on a floor: the `Units` sheet columns (code, entrance, property type, typology, net/gross/contract area, orientation, currency, pricing method + price per m² or fixed price, status `AVAILABLE`/`BLOCKED`, notes).
   - **Edit** any of them. Codes and floor levels are fixed after creation (they are the import's natural keys). A unit's status is never changed here; use block/unblock and the sales flows.
3. **Floor plan:** the **Floor plan** link on each floor opens the architecture editor on that building and floor. Upload the `FLOOR_PLAN_SVG`, draw one polygon per unit, save, **submit**; a publisher approves. The pickers list manually created floors and units.
4. **Publish** the project from the "Public website" form. `/residences/<slug>` then shows the facade/floor hover and the click through to the apartment.

**Same rules as the import:** decimals, ranges, enums, required fields, unique codes (`exists`), entrance and floor must exist in the building (`unknown_parent`), net > gross is a warning, price rounding is a warning, new units only `AVAILABLE`/`BLOCKED` (`status_requires_migration`), locked units cannot change (`locked_unit`). Errors return HTTP 422 with translated messages; nothing is saved.

**Archive instead of delete:** a unit can be archived only if it is available/blocked and never had a reservation, sale or clearing allocation. A floor, entrance or building can be archived only if it has no active unit. Archived records disappear from inventory, the floor-plan explorer and the website, cannot be reserved or sold, and stay in the history. **Restore** brings them back. A re-import that references an archived record reports `archived` instead of reusing it.

**Merge units (one unit sold as one):** when the client sells two or more units as a single one (e.g. `K4A1` + `K4A2`), use **Merge units** on the floor in the structure page (`units:write`):
- pick two or more **free** units of the same floor and entrance (available or blocked, never reserved, sold or in clearing), give the **new code** (the client's), typology, notes and a **reason**;
- the new unit gets the **summed** net, gross and contract areas, **no price** (set it with the usual price change), status `AVAILABLE` (`BLOCKED` if a source was blocked);
- the source units are **archived, never deleted**, and keep a link to the new unit (`merged_into_id`); the unit page shows "Merged into …" / "Merged from …" with links;
- **floor plans:** every published floor plan of that floor that had polygons for the sources gets a **draft** (or the architect's open draft of the same file is used) where those polygons point to the new unit. Messaj Construction accepts several polygons for one unit, so nothing is redrawn. The live plan stays published until the architect submits the draft and a publisher approves it; meanwhile the website hides the polygons of the archived units. Coverage no longer asks for archived units;
- **Split** (on the merged unit, structure page or unit page) undoes it while the merged unit is still free: it is archived, the original units come back and their polygons return to them in the draft. A merged source cannot be restored on its own (409); Split is the way back.

Errors: fewer than two units `unit.merge_count` (422), different floor/entrance/currency `unit.merge_scope` (422), a unit in use `structure.unit_in_use` (409), a taken code `exists` (422). Everything (new unit, archives, plan drafts, audit `unit_merge` / `unit_unmerge`) commits in one transaction.

**Replacing a floor plan:** when the architect sends a new drawing, upload it on the same floor (same view) in the architecture editor: it becomes a new version (v+1) and the old one stays live until the new one is approved; **Edit polygons (no new upload)** changes only the polygons.

**Real floor names:** the floor label (e.g. `Kati përdhe''`, `Kati 6''`) is shown everywhere instead of a number built from the level: inventory, unit page, architecture editor (label first, level after it), public project page, facade tooltips and the public apartment page. Floors without a label keep the generic name (`Përdhe`, `Kati N`, `Bodrum N`).

**Two plans for one floor:** a floor may have several floor plans, one per **view key** (e.g. the lower and upper level of a duplex floor: `niveli-poshte`, `niveli-siper`). On `/residences/<slug>` the floor shows a switcher above the plan (`?view=`); the button text comes from the view key (`niveli-poshte` → "Niveli poshte"), and `default` is shown as "View 1".

**History:** every create/update/archive/restore is in the append-only audit log with who, when, before and after. The structure page shows the project history and, through **History**, the history of one building, floor or unit. The unit page's **Activity** tab shows the same for the unit.

**Project documents:** the project page has a **Documents** panel (`project_id` owner). Upload a permit or specification, then **Replace** it: the new file becomes v2 and the old one `SUPERSEDED`. Uploading project documents needs `projects:write`.

**API:** `POST /projects`, `PATCH /projects/{id}`, `GET /projects/{id}/structure`, `GET /projects/{id}/history`, `POST /projects/{id}/buildings`, `PATCH /buildings/{id}`, `POST /buildings/{id}/entrances`, `POST /buildings/{id}/floors`, `PATCH /floors/{id}`, `POST /floors/{id}/units`, `PATCH /units/{id}` (with `version`), `POST /{buildings|entrances|floors|units}/{id}/archive` and `/restore` (with `reason`), `POST /units/merge` (`unit_ids`, `code`, `typology`, `notes`, `reason`; answers the new unit and `plan_regions_moved`), `POST /units/{id}/unmerge` (with `reason`).

## 2. Architectural assets

**Import Center → What do I upload?** (opens by itself when a project is chosen; choosing a project in the selector opens it at once). Every kind of file has its own card, so nobody has to know the internal asset types:

| Card | What it is | Next step after the upload |
|---|---|---|
| Upload the facade | Photo or render of the building (JPG, PNG, WebP, SVG) | **Draw floors and publish** (editor) |
| Upload the floor plans | One plan per floor (SVG preferred, PNG, JPG, WebP; not PDF) | **Draw units and publish** (editor) |
| Upload the apartment plans | Inside plan of one apartment (SVG, PNG, JPG, WebP, PDF) | **Publish now** |
| Upload photos for the gallery | Project photos; the first published one is the cover (JPG, PNG, WebP) | **Publish now** |
| Upload technical documents | PDF and AutoCAD sources (DWG, DXF) | Submit for review |

Each card shows how many files are already published or waiting. Opening one gives a short 3-step instruction, a drop zone that accepts only that kind of file, and a table with only the columns that kind needs (the object is picked for you when the project has a single object; with several, one selector applies it to all files). Nothing else has to be chosen: the type is already known, so there is no "Reviewed" tick. After **Upload**, the page says what to do next and lists the uploaded files with the right button.

**Mixed upload** (the *Mixed* tab) is the original bulk table for many different files at once:

1. Drop many files at once.
2. A mapping is suggested from the file name (or from a manifest).
3. Every row shows **Matched / Ambiguous / Unmatched / Invalid** with reasons.
4. Ambiguous or unmatched rows must be completed and ticked **Reviewed**.
5. **Upload … as drafts.** Uploads show progress and can be cancelled. **Nothing is published by file name.**

### File-name conventions

Configurable through `ASSET_FILENAME_PATTERNS`; matching ignores case.

| Example | Suggested mapping |
|---|---|
| `Building_A_Facade_North.png` | Facade render of building A |
| `Building_A_Gallery_01.webp` | Gallery image (building A) |
| `Building_A_Entrance_01_Floor_02.svg` | Floor plan, building A, entrance 01, floor 2 |
| `Building_A_Entrance_01_Floor_02.pdf` | Original PDF of that floor plan |
| `A-201.svg` / `A-201.pdf` | Apartment plan / original PDF of unit A-201 (A201 also matches) |
| `*.dwg`, `*.dxf` | CAD source (stored, not converted) |

Optional **manifest** (CSV or the XLSX `Asset Mapping` sheet), columns: `filename, kind, building_code, entrance_code, floor_level, unit_code`.

### Cover and gallery photos

A project's **cover** is its first published gallery photo. The ERP (project list, project page, overview, sale and unit pages) and the public website read it from the same place, so they always show the same picture.

1. Import Center → **Upload photos for the gallery** (or, on the project page, card **Gallery** → **Upload photos**). Drop one or many photos.
2. They are uploaded as drafts. Press **Publish now** on each (Architect, Administrator, Sales Manager); other roles use **Submit for review** and an Administrator or Sales Manager publishes.
3. To change the cover, click **Set as cover** under any published photo (Administrator, Sales Manager). It moves first; the other photos keep their order. The change is audited (`asset_cover`).

A project without published photos shows a neutral placeholder, in the ERP and on the website, never another project's or a demo photo.

### Sales album: plans with photos and automatic polygons

**Fastest: one floor at a time, no manifest.** Import Center → Assets → **Upload a floor from the album**:
1. Choose the building, the floor and the plan: **Main plan**, or **+ Another plan of the same floor** with a code (e.g. `niveli-0-siper` for the upper level of a duplex). Each plan of a floor gets its own polygons; the unit plans are shared.
2. Drop the floor plan (PDF, SVG or image) and the album pages: one PDF per apartment, or the whole album as one PDF (one page per apartment). File names do not matter.
3. **Link and draw.** Each page is linked to the unit named in its own title ("PLANIMETRIA E AP. 30 … KATI +3" → the floor's unit 30); a file named after the unit code (`Q2-K3A30.pdf`) is linked by its name. A file that names no apartment is the floor plan. A page that names another floor is not linked (tick "also link pages that name another floor" when the album's floor numbers differ from Messaj Construction's). Pages are saved as unit plans (whole page with photos) and the floor plan gets one polygon per unit from the album's key plan.
4. Check the preview: the floor plan with its polygons (click one to open the editor), "N of N units linked", and the units without a polygon or without an album page by code.
5. **Publish** publishes the floor plan (only when every unit has a polygon, as always) and the floor's draft unit plans in one step. A floor plan that replaces a published one asks for the alignment confirmation first.

API: `GET /floors/{id}/album` (state), `POST /floors/{id}/album/files` (one file, `architectural_assets:upload`), `POST /floors/{id}/album/map` (`architectural_assets:map`), `POST /floors/{id}/album/publish` (`architectural_assets:publish_own`).

**Whole project with a manifest:**

1. Upload the floor plans (SVG, or PDF: cropped to the drawing) and the album pages **as PDF**, one per apartment, kind `UNIT_PLAN`. "Mixed upload" with the manifest links each file to its floor and unit. A PDF unit plan is kept as an image of the whole page, photos included; its original PDF is kept privately as the key-plan source, so one file per apartment is enough.
2. **Import Center → Assets → "Link plans to units from the sales album" → Generate polygons for all floors.** Every draft floor plan gets one polygon per unit from the album's key plan; the table shows per floor how many units are linked, labels without a unit and units without a polygon. Floors that already have polygons are left as they are unless "also replace" is ticked.
3. Check a floor with **Open** (floor-plan editor) and fix anything by hand, or press **Publish complete floors**: only floors where every unit has a valid polygon are published.
4. Manually, per floor: in the floor-plan editor, **Propose from album** → check the list (`AP_11 → unit`) → **Add regions to draft** → save → publish.

Needs `architectural_assets:map` (generate) and `architectural_assets:publish_own` (publish): Architect and Administrator. See `architectural-file-formats.md` for how the key plan is read.

### Polygons and publication

Open **Draw polygons in the editor** (the project page, section *Architectural assets*):

1. Choose the version, then choose a floor (facade) or a unit (floor plan).
2. Click to place vertices, then **Close polygon**.
3. Edit the polygon:
   - drag vertices, or use the arrow keys (Shift for larger steps);
   - insert or remove points;
   - undo and redo;
   - zoom and pan;
   - **Preview**.
4. **Save configuration** keeps a draft.
5. The architect clicks **Submit for review**.
6. An Administrator or Sales Manager ticks **Approve and publish**, or uses **Reject** with a reason.

Coordinates are stored normalised (0–1) over the image, so they stay aligned at every size. The API rejects:

- polygons with fewer than 3 points, duplicate points or zero area;
- a facade polygon not linked to a floor of the same building;
- a plan polygon not linked to a unit of that floor (and entrance);
- publishing a facade or plan without polygons.

A replacement version starts **without polygons**. The published version stays live until the replacement is mapped and approved.

### Colour and effect of the facade hover

In the facade editor, the **Drawing style** panel (right of the image) sets how a floor looks when a visitor hovers it, for the whole facade:

- **Colour:** ready-made swatches or any colour from the picker.
- **Effect:** *Spotlight* (the floor is lit, the rest of the building darkened; default), *Glow*, *Fill* or *Outline only*.
- **See the effect** opens the preview, where hovering a floor shows the chosen look.

While the facade is a draft, the style is saved with **Save draft**. On a **published** facade, change it in the same panel and click **Save style**: it applies at once, without a new version or a second review (permission `publish_own`). The style is stored on the asset (`architectural_assets.style`) and is also served to the ERP explorer; floor plans keep the availability colours.

### Editing a published facade or floor plan

A published drawing is read-only. To change only its polygons, select it and click **Edit polygons (no new upload)**: it starts a draft (v+1) from the same file with the current polygons, so nothing is uploaded again (pressing it twice opens the same draft). To replace the picture itself, click **Create new version (edit)**.

In the editor, **Ctrl+C / Ctrl+V** copies the selected zone (or use **Duplicate as unmapped**). The copy lands below the original, unmapped; drag it (**Move region**) or use the arrow keys, then choose its floor under **Link inventory entity**. Building, kind, entrance, floor and unit are pre-filled. The new file starts as a draft (v+1) while the published version stays live. If the dimensions are unchanged, **Inherit published polygons** copies the geometry; adjust it, save and submit. When the publisher approves, the old version becomes `SUPERSEDED`.

### Where the published assets appear

| Place | What is shown |
|---|---|
| Public website (`/residences/<slug>`) | Facade hover, floor plans, apartment plans, PDF downloads. |
| ERP **Unit Inventory → Floor plan** (FR-019) | The same assets and polygons, keyed by floor and unit id, plus drafts for editors and an internal detail panel filtered by role. |

## 3. PDF plans

**Download floor plan (PDF)** and **Download plan (PDF)** serve the approved original PDF linked to the same floor or unit when one exists. Otherwise a vector PDF is generated from the approved SVG (or raster). The generated page is A3, keeps the original proportions and has:

- a header with MESSAJ CONSTRUCTION branding, project / building / entrance / floor / unit, version and publication date;
- "No verified scale";
- "Staging illustration", for fictional drawings.

Public PDFs carry public information only. Internal PDFs (`?internal`) need a staff session.

## 4. Readiness

**Import Center → Readiness** lists:

- project information, buildings and entrances, floors, units, units with complete areas;
- facades per building, floor plans, floors with mapped polygons, apartment plans, gallery;
- source documents, contract templates, last validation errors, publication.

Each item shows a status (Missing, Uploaded, Processing, Validated, Mapped, Ready for publication, Published, Rejected). The project is **Ready** only when every required item is published or ready. Export as PDF, XLSX or CSV.

## 5. Sample package

`docs/onboarding-sample/` holds a complete fictional package for the new project "Liqeni Apartments" (code `LAK`):

- the inventory template and a filled workbook;
- a facade, floor plans and apartment plans (SVG + PDF);
- `asset-mapping.csv`;
- six DOCX contract templates;
- a technical PDF.

Regenerate it with `python -m app.onboarding_kit <dir>`. Never import these fixtures into Production.
