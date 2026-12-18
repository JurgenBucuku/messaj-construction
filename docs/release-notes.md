# Release notes

## Street view and customer request notifications — 18 December 2026 (not deployed)

### New
- **Street view** in the full-screen explorer (`/residences/<project>/explore`): the complex at eye level, one full-screen render at a time.
  - **Opening it:** the **Street view** button in the top bar, or `?view=street` in the link. **Back to the buildings** (top left) or Esc returns to the facades.
  - **Each place** has a large name with its number (for example 01 / 05). The picture drifts slowly, and moving on swings it in the direction of travel.
  - **Cards at the bottom** show every place with a picture, its name and a line under it. A thin line on the current card shows when the tour moves on by itself.
    - The tour pauses while the mouse is over the cards.
    - ← →, the arrows, dragging or a card change the place.
    - The square button switches to full screen.
  - **Lighting:** Dusk / Day / Night switch to a dusk or night picture of the same place, with lit windows and street lamps lighting the roads and pavements. A place with no such picture is tinted instead.
  - **On a phone** the cards scroll sideways.
- **How to add a place:** in the studio, upload the render as a **Gallery** picture on any building of the project, with view key `street-1`, `street-2`, … (that is the order). Then give it a name and a caption in both languages with `PATCH /architecture/{id}/caption`, and publish.
  - A picture without a name is not shown.
  - The name and caption can be changed while the picture is published; no new version is needed.
  - The studio has no form for them yet.
  - **Dusk and night:** upload another Gallery picture with the same view key and lighting Dusk or Night. These pictures never appear in the project gallery and cannot be a cover.
- **Rezidence Family Qerret** has five places, from renders not used anywhere else: Promenade (B_19), Terrace (A_6), Main entrance (A_4), Palm avenue (A_2), Park corner (B_18).
  - Their dusk and night pictures were made from the day renders (new sky, lit windows, street lamps). Real dusk/night renders can replace them later.

### Removed
- **The aerial view** (top-down and low-angle tours with building outlines) and its building outlines on gallery pictures. Its pictures were archived.
### Fixed
- **A new customer request now reaches everyone who may open it.** The notification goes to the same people the request queue shows it to:
  - the person it is routed or assigned to;
  - the Administrator and Sales Managers;
  - for a request still in the shared queue: Sales Agents;
  - for a financial question: Finance.
  - Project-restricted staff only get requests for their projects.
  - When a customer withdraws a request, the same people are told.
  - Before, only managers and admins were notified (or only the routed person), and restricted staff never were.
- **Readable request notifications.** The bell and the full list used to show request notifications as an empty payment line. They now show:
  - the request type (Reservation, Visit, …, or "Cancelled");
  - the reference;
  - project and unit;
  - the customer.
- **Request notifications open the request.** Clicking one opens it in Customer Requests, and opening a request marks your notifications about it as read.
- **"See all" for Sales Agents** now leads to Customer Requests instead of Collections, which they cannot open.
- **The bell closes** after you follow one of its links or click outside it.

## Full-screen explorer with day, dusk and night — 17 December 2026 (not deployed)

### New
- **Full-screen explorer** (`/residences/<project>/explore`):
  - The facade render fills the screen. Floors light up on the picture and on the floor rail (K7 … K0, P-1 for parking), and a tooltip shows the floor's units and m².
  - Clicking a floor opens a side panel listing its units, filtered by layout. Each unit links to its page, and the panel links to the floor plan.
  - Buildings switch with a crossfade and a light zoom (‹ › buttons, thumbnails, ← → keys).
  - SQ/EN switch. Responsive below 760 px.
  - The project page's **Explore the building** button opens it. The explorer section also has an **Open the full-screen view** link.
- **Day / Dusk / Night:**
  - The same camera in three lights, crossfaded in 1.3 s (keys 1 2 3). Dusk is the default.
  - Twinkling stars at night. The highlight is white by day and gold at dusk and night.
- **Dusk and night renders in the studio:** when uploading a **Render**, choose **Lighting** (Day, Dusk or Night). A dusk or night picture:
  - is published like any render;
  - needs no floor zones, because it uses those of the day render;
  - does not replace the day render.

  Migration `0021` adds `architectural_assets.lighting`. Rezidence Family Qerret has dusk and night pictures for Objekti A (`B_15`) and Objekti B (`B_13`).
- **Floor plan over the facade:** **Floor plan** in the floor panel opens the plan in the explorer, without leaving the page:
  - The camera moves in on the floor and blurs the facade. The plan is cropped to the units, so the paper margins and title block are hidden.
  - It is shown as a navy **Blueprint** with a grid (or the **Original** drawing), revealed by a gold scan line. The units then light up from left to right.
  - Hovering a unit, on the plan or in the list, lights it on both, with a tooltip.
  - The layout filter dims the other units.
  - Split levels and duplex views get their own buttons ("Kati përdhe'", "Kati përdhe''").
  - A small facade in the corner shows the current floor.
  - Keys: ↑ ↓ change floor, ← → change view, Esc goes back to the facade.
- **New display font and hairlines:** headings, numbers and the logo on the whole site (public, back-office, portal, explorer) use **Source Serif 4** instead of Fraunces. The header has a thin-line house mark with a hairline between the logo and the menu. The statistics band uses hairline rules over large serif figures (utilities `hairline-t`, `hairline-b`, `hairline-v`).
- **Availability stays private (FR-041):**
  - The explorer shows no available/reserved/sold counts.
  - Units show their layout, net area and price ("price on request" while prices are not published).

Client request of 16.12.2026 ("Kërkesa për programuesen").

### New
- **Change a unit's code:** on the structure page each unit has a **Code** button that gives it the code Messaj Construction registers, e.g. the studios as `Q2/BK1A1`. A reason is required, the change is in the unit's history (before/after), and the new code must be free in the building (case-insensitive). Any status is allowed: the code is the unit's name, not a commercial term, and documents already issued keep the code they printed. Other units are not touched. `POST /units/{id}/code` (`units:write`). The general unit edit still never changes the code (it is the key the import and file matching use).
- **Bank and cash per due date:** the payment schedule editor (reservation terms and new sale) has one row per due date with a **Bank** and a **Cash** amount (and **Clearing** where allowed), the row total, and a **Totals** row for bank, cash and the whole schedule that follows every change. The generator has a **Mixed (bank + cash)** method with a **Bank %** that splits every due date, down payment included. Each filled-in amount is saved as its own installment, so payments, reminders and Alpha are unchanged.
- **Split shown on the schedule itself:** the sale's installment plan and the Collections lists (overdue, today, this month, upcoming) show the amount under **Bank** or **Cash** (Clearing when present) with a totals row: bank, cash and grand total (Collections also totals paid and balance). Cancelled installments do not count. Before, only the Forecast tab split bank and cash.

### Fixed
- **Polygons from the sales-album key plan now land on the walls.** "Link and draw" / "Propose from album" used to stretch the key plan over the whole drawing box of the floor plan, which also holds ramps, pergolas and outside stairs: on the Qerret duplex floor every unit was shifted by up to 15 % of the plan and neighbours overlapped, so the editor refused to save. The key plan is now moved and scaled (separately in x and y) until its dividing lines lie on the plan's long wall lines, searched inside the drawing; on the duplex floor the result is within 0.5 % of a hand-drawn mapping, with no overlaps. Also: a flat whose cell is drawn with separate dividing lines (no closed outline of its own, e.g. AP_06 and AP_07 of the duplex floor) is now found from the line network around its label. Works for SVG and raster floor plans; a plan with no clear walls keeps the old whole-drawing fit. Still a proposal: check the polygons before publishing.

### Changed
- **No demo text on the public website:** the footer notice no longer says the data is fictional ("Availability and prices may change and are not an offer."), and the login page no longer shows the demo project's name and date over the picture. The demo login accounts are still listed on the login page.
- **Camera transition between buildings on the public explorer:** switching building (Objekti A ↔ B) zooms the facade towards the side of the next building and blurs it out, then the new facade settles from a slight zoom and the floor list fades in (about one second, no page jump). Plain navigation when the system asks for reduced motion.
- **Facade and floor effects on the public explorer:** the first time the facade is on screen, its floors light up one after the other from the ground to the roof. Clicking a floor (on the picture or in the list) zooms the camera in on that floor, then the floor plan arrives out of a blur and its flats light up in turn. No effects when the system asks for reduced motion, and none in the ERP.
- **Split-level storeys listed once on the public site:** floors whose names differ only by primes ("Kati përdhe'" and "Kati përdhe''", building B) appear once in the floor list as "Kati përdhe (dupleks)" / "Ground floor (duplex)", with combined counts. The floor's section has one button per level. The database keeps the two floors and their units unchanged.
- **Seed with the demo projects removed:** when none of the demo projects (OBR, GPK, CTG) exist, the startup seed no longer runs the demo deals, portal, architecture and website steps. Before this it crashed and the API did not start.
- **Floor names in the architecture editor:** the floor list shows the floor's own name ("Kati 3"), and adds the level only when two floors of a building share a name. Building B's floors are named one below their level, so they had shown as "Kati 3 · 4".

### Data (local database, not code)
These were applied once on the development database with a script that goes through the services, so every change is in the audit log with a reason. They are not a migration.
- **Building B ground floors published:** the floor plans of Kati përdhe' and Kati përdhe'' and their 20 album pages were loaded through the album import API, with 10 of 10 polygons on each floor. On Kati përdhe' the automatic fit had taken the garden line instead of the veranda edge, so its polygons were stretched vertically onto the flats before publishing.
- **Building A duplex floor, upper level:** `Q2__KATI 0''` was added to the duplex floor (level 0) as a second plan view, `niveli-0-siper`, mapped from the album (28 of 28) and published. On the public site a floor whose plan views are levels (`default` + `niveli-…`) names its buttons like the drawings, "Kati përdhe'" and "Kati përdhe''", as in building B.
- **Qerret, buildings A and B** (client inventory of 16.12.2026):
  - Building `Q2` became **A** ("Objekti A") and `Q1` became **B** ("Objekti B").
  - Floors 6' and 6'' are now **Kati 6** and **Kati 7** in both buildings.
  - Codes in A: `Q2/K6BA*` became `Q2/K7A*`.
  - Codes in B: `Q1/K{n}A*` became `Q2/BK{n}A*`. The two ground floors were `Q2/BK0A*` (0') and `Q2/BK0BA*` (0''); on 17 December, at Messaj Construction's request, they became `Q2/N1BK0A*` (0') and `Q2/N2BK0A*` (0''), 20 units, no deals, audited.
  - The 20 hotel units `Q2/HK*`, which repeated floors 1–2 of B, are archived.
- **Real contact details on the website (17 December):** the contact page shows +355 69 238 6456 and info@messaj.demo as call/mail links. The fictional office address and the "demo data" notes on the contact page and in the footer are gone. The same phone and email are saved in the website content (draft and published), so the footer, home and About pages show them too.
- **Demo projects off the website:** CTG, OBR and GPK are unpublished. They stay in the back-office because they hold demo sales. The fictional homepage texts and contact details were cleared.

## Merge units, real floor names, two plans per floor — 15 December 2026 (not deployed)

### New
- **Upload a floor from the album (no manifest):** Import Center → Assets → **Upload a floor from the album**: choose the floor, drop the floor plan and the album pages (one PDF per apartment or the whole album), **Link and draw**, check the preview, **Publish**. Each page is linked by the apartment named in its own title ("AP. 30 … KATI +3") or by a file name equal to the unit code; a page of another floor is not linked. Pages become unit plans with photos, the key plan draws the polygons, and Publish releases the floor plan (complete coverage) with its unit plans. A floor with two plans (a duplex: 0' and 0'') takes the second one as another view of the same floor ("+ Another plan of the same floor", code e.g. `niveli-0-siper`). Tested on Q2 floor 3: 40 of 40 units linked from neutral file names in under a minute. `GET /floors/{id}/album?view=`, `POST /floors/{id}/album/files|map|publish` (`view_key` / `view`).
- **Merge units:** on the structure page, **Merge units** combines two or more free units of one floor into a new unit with the client's code and the summed areas (no price). The source units are archived, never deleted, and link to the new unit. Their polygons on the published floor plans move to the new unit in a **draft** for the architect to check; the live plan stays until the draft is approved. `POST /units/merge` (`units:write`).
- **Split:** undoes a merge while the merged unit is free (no reservation, sale or clearing): the original units come back with their polygons (in the draft). `POST /units/{id}/unmerge`.
- The unit page shows "Merged into …" / "Merged from …" with links.
- **Two plans for one floor:** on the public project page, a floor with several floor plans (one per view key, e.g. the two levels of a duplex) shows a switcher above the plan (`?view=`).
- Migration `0020` adds `units.merged_into_id`.
- **The Architect can import inventory:** new permission `inventory:import` (Administrator, Sales Manager, Architect) replaces `projects:write` + `units:write` on the Import Center inventory endpoints. The Architect still cannot edit projects, units or prices elsewhere; the workbook's own validation applies. Project-restricted users are still refused.
- **Import updates floor names:** importing a workbook again renames existing floors when the `Floors` sheet gives a label (e.g. `Kati 6'`, `Kati përdhe (dupleks)`); a blank label never overwrites one. The preview shows them as floor updates.
- **Drawing editor: plan first, actions on top.** The plan is now in the first screen: a sticky bar above it holds the status, "Unsaved changes", **Save draft**, **Publish now** / **Submit** / **Approve** / **Reject**, **Archive** and, on a published drawing, **Edit polygons** (publish and submit open a dialog with the note, exclusions and confirmation). The upload form moved below the editor, collapsed. Large empty gaps are gone (the left column no longer stretches to the height of the unit list, which is now a sticky, scrollable panel). Arrow keys move the selected zone or the selected point in every editing mode (Shift = bigger step); clicking another zone while drawing switches to adjust mode.
- **Long lists start short:** the "units on this floor" panel of the floor-plan editor shows the first 8 units with a **Show more (n)** / **Show less** button (reusable `ShowMore` component).
- **Publish now with exclusions:** the editor's "Publish now" form lists every floor or unit without a polygon with a reason field (for a facade, prefilled "Not visible in this view": underground parking, a top floor hidden behind the cornice), so a view can be published without drawing everything. Before, only the review page had these fields and publishing failed with "The mapping must be complete or have approved exclusions".
- **Sales album → plans and polygons, in the UI:** a PDF uploaded as apartment plan is kept as an image of the whole page with its photos (a PDF floor plan is cropped to the drawing). In the floor-plan editor, **Propose from album** reads the album's key plan ("Pozicionimi i AP. në planimetri") and proposes one polygon per unit (`AP_11` → the floor's unit 11). In the Import Center → Assets, **Generate polygons for all floors** does it for every draft floor plan (report per floor) and **Publish complete floors** publishes those that cover every unit. `GET /architecture/{id}/album-proposals`, `POST /projects/{id}/architecture/auto-map`, `POST /projects/{id}/architecture/publish-ready`. New API dependencies: pypdfium2 (Apache-2.0/BSD), shapely and numpy (BSD).
- **Apartment sheet on the floor plan (public site):** clicking an apartment on a floor plan opens its sales sheet, like a page of the sales album: the unit plan, typology, floor, net and gross area, building, price (or "on request"), its position highlighted on the floor plan, and Book a visit / Request information / View apartment / Download sheet (PDF). Accessible native dialog (Esc, focus trap, click outside closes). The unit list beside the plan is in natural code order.
- **Drawings readable in dark mode:** floor plans (black lines on a transparent background) are always shown on white paper; the selected unit is outlined in teal. Context-only drawings (position on the floor) show no zoom toolbar.
- **Active project kept everywhere:** the project chosen in the top bar is saved (cookie `messaj_project`) and every project page opens on it when its address names no project: Studio (facade, floor plans, apartments, assets…), inventory, Import Center, sales, contracts, clearing, reports, overview. Choosing a project in the top bar keeps you on the same page; choosing one inside a page (Studio scope, filters, `/projects/{id}`) updates the top bar. An explicit "all projects" filter is respected. The API still checks access on every call.
- **View site (top bar):** Administrators, Sales Managers and Architects (anyone who changes what the website shows) get a **View site** button, like WordPress. It opens the public page of the project in use (`?project=`, `?project_id=` or `/projects/{id}`) in a new tab, or the public home page when no published project is selected. Public pages read the API without cache, so published changes show at once; drafts stay private.
- **Re-import:** in Import Center → Inventory import, an applied or cancelled batch (preview and history) has a **Re-import** button. It validates the stored file again as a new batch against today's inventory; nothing is written until that batch is confirmed. `POST /imports/{id}/reimport` (`projects:write` + `units:write`).

### Changed
- **Real floor names:** the floor's own label (e.g. "Kati 6''", "Kati përdhe''") replaces the generic "Floor N" in inventory, the unit page, the architecture editor, the public project page, the facade tooltips and the public apartment page. The API returns `floor_label` on units and `floor_labels` on public buildings.

### Fixed
- Floor-plan coverage no longer asks for polygons of archived units.
- **Live reload of the web in Docker:** Turbopack ignored `WATCHPACK_POLLING`, so on Windows the dev container never saw edits and needed a restart. `next.config.ts` now polls (`watchOptions.pollIntervalMs`) when `WATCHPACK_POLLING=true`, which only `docker-compose.dev.yml` sets.
- The public apartment sheet closed itself right after opening under `next dev`; the language switch no longer logs "Encountered a script tag"; the dev server accepts tunnels (`allowedDevOrigins`).

## Facade hover style — 12 December 2026 (not deployed)

### New
- **Colour and effect of the facade hover:** in the facade editor, the architect chooses the colour (swatches or any colour) and the effect (spotlight, glow, fill, outline) of a hovered floor, with a live preview. It also works on a published facade (**Save style**, no new version). The public website and the ERP explorer show the chosen look.
- Migration `0019` adds `architectural_assets.style`; `PATCH /architecture/{id}/style` changes it on a live facade (`publish_own`).

- **Edit polygons without a new upload:** a published facade or floor plan has an **Edit polygons (no new upload)** button. It creates a draft (v+1) from the same file with the polygons and style copied; the live version stays published until the new draft is approved. `POST /architecture-configuration/{id}/edit-copy` (`assets:map`; 409 on a drawing that is not published; repeating it returns the open draft).

- **Copy and paste a zone in the editor:** select a zone, Ctrl+C then Ctrl+V (or **Duplicate as unmapped**). The copy is unmapped and lands one zone-height below the source (each paste keeps stepping), ready to be moved and linked to its floor. In **Move region** mode the arrow keys nudge the whole zone (Shift = larger step).

### Fixed
- Switching language no longer resets a dark screen to light: the saved colour theme is independent of the language (public site, portal and back-office).

### Changed
- The default hover look is now a spotlight: the floor is lit in teal with a white outline and glow while the rest of the building is darkened (it was a faint green fill).

## Searchable pickers — 12 December 2026 (not deployed)

### Changed
- **Lookup fields:** pickers of dynamic data (floor, unit, building, entrance, project, customer, assignee, contract, document/CAD version, polygon target) are now searchable: type part of the name (case and accents ignored, so "kati i pare" finds "Kati i parë"), then pick from a scrollable list with the mouse or the keyboard (arrows, Home/End, Enter; Escape restores). Short fixed lists (status, type, orientation, currency, method, language, role) stay ordinary dropdowns.
- Same field names, defaults and dependent resets as before; filter bars still apply on pick.

### Fixed
- Facade and floor-plan editors no longer report a hydration mismatch for polygon tooltips.

## P04 Advanced Architectural Studio

Studio adds an interactive property tree, normalized regions, independent view codes, SVG matching preview and mapping validation. The shared public and ERP Explorer adds view selection and a keyboard-accessible object list. Public apartment details can generate a localized marketing PDF. An authorized JSON configuration round trip creates drafts.

The release API distinguishes public originals, technical documents and issued construction material. Technical decisions apply to a specific submitted revision. Issued construction files require a named recipient and current project grant. Historical restoration creates an audited draft.

Additive migrations `0014`–`0016` preserve the existing project, building, floor, unit and asset IDs. The [P04 implementation report](p04-implementation-report.md) records local checks and the client pilot dependencies.

## Architectural Studio — 6 December 2026 (not deployed; awaiting authorization)

### New
- **Architectural Studio** (`/studio`): the Architect's landing workspace, with these sections:
  - Dashboard
  - Projects
  - Architectural Assets
  - Facade Polygon Editor
  - Floor Plan Editor
  - Apartment Plans
  - CAD & Technical Documents
  - Design Change Requests
  - Asset Versions (with audit history)
  - Publication Requests
  - Notifications
- **Permissions:** seven granular permissions, `architectural_assets:view|upload|edit|map|submit_review|publish|archive`.
- **Publication review:**
  - `DRAFT → PENDING_REVIEW → PUBLISHED`, plus `REJECTED`, `SUPERSEDED` and `ARCHIVED`.
  - The manager approves from a visitor-experience preview: facade hover, then floor click, then the plan with live availability.
  - The previous version stays live until the replacement is approved.
- **Replacement alignment:**
  - A same-size replacement may inherit the published polygons explicitly.
  - A changed size never reuses coordinates.
  - In both cases the architect confirms alignment on submission.
- **Notifications:** publishers are notified of new requests; the architect is notified of approval or rejection.
- **Document ownership by role:** enforced on upload. For example, only Finance and Admin upload payment proofs, and only sales roles upload contract scans.

### Changed
- Saving geometry never publishes. The "Approve and publish" checkbox is replaced by "Submit for publication approval".
- The Sales Manager no longer edits polygon geometry.
- The `ASSET_PUBLISHER_ROLES` setting is removed.

### Fixed
- Marking notifications as read is now limited to the user's own notifications.
- Seeded staging assets are marked `PUBLISHED`; they were left in `DRAFT`.


## Onboarding readiness — 6 December 2026 (not deployed; awaiting authorization)

### New
- **Project Import Center** (`/projects/import`), with tabs:
  - readiness;
  - inventory import (upload → dry run → preview → confirm, with a CSV validation report);
  - bulk architectural upload with mapping suggestions and mandatory review;
  - contract templates;
  - import history.
- **Inventory XLSX/CSV import:**
  - template and fictional sample;
  - row-level validation;
  - idempotent re-import;
  - reserved/sold units protected;
  - new projects created unpublished.
- **Contract templates (DOCX):**
  - versioning, activation and preview;
  - validated placeholders;
  - contract DOCX generation that records the template version and never alters signed contracts.
- **PDF plans:** floor and apartment plans download as PDF on the public site and in the ERP. The approved original PDF is served when one exists; otherwise a vector PDF with a branded header and no invented scale.
- **Architectural review workflow:** draft → submitted → published/rejected, with review notes.
- **CAD and video sources:** DWG/DXF stored unchanged (never converted or published); MP4 with a browser codec accepted.
- **Fictional onboarding package** in `docs/onboarding-sample/`, regenerable with `python -m app.onboarding_kit`.

### Changed
- **FR-019:** the ERP Unit Inventory floor-plan view now uses the same facade/floor/apartment assets and polygons as the public website.
  - It shows the full status palette: available, reserved, contracted, sold, clearing, unavailable.
  - The internal detail panel is filtered by role.
  - The old schematic plan was removed.
- **Public project page:** plans drawn for a specific entrance are shown when no entrance is selected.
- **Payment calculator:** amounts show cents, so the rounding absorbed by the last instalment is visible.
- **Configuration:** per-asset-type upload limits (`ASSET_MAX_BYTES`), file-name conventions (`ASSET_FILENAME_PATTERNS`), import and template limits, and `LOGIN_RATE_LIMIT_PER_MINUTE` (default 20).

### Security
- `GET /units/{id}` no longer returns customer names or agreed prices to roles without customer or sales read rights, such as Architect and Viewer.
- Technical attachments and CAD sources are never served on the public site.
- **Upload checks:**
  - XLSX and DOCX are bounded against zip bombs and processed without extraction;
  - macros are rejected;
  - SVG parsing goes through defusedxml with an allow-list.

### Database
- **Migration 0010:**
  - `import_batches` and `contract_templates`;
  - `contracts.template_id/template_version`;
  - `units.notes`;
  - review/processing/source/page-count metadata on `architectural_assets`.
- Additive; existing published assets are marked `PUBLISHED`. Reversible.

### Tests
- API 91 passed; Vitest 18 passed; Playwright 25 passed (V8 flow, clearing, onboarding, negatives, public site, workspaces).
- Ruff, Mypy, TypeScript and ESLint clean; production build OK.

### Not included / external
- Real MESSAJ CONSTRUCTION files and templates.
- A verified CAD converter.
- Historical sales migration.
- Alpha WRITE (`ALPHA_WRITE_ENABLED=false`).


## P01.2

P01.2 adds project context, project grants, hierarchy constraints and status-neutral public discovery. Reservation retries can use Idempotency-Key. Financial reports and export paths share project scope. See implementation-status.md for verification.


## P01.3 project integrity and property records

Revision 0013 adds auditable unit assignments and same-sale receipt ownership. The property record now links technical plans, deals, collections, documents and activity through role-gated tabs. Added Engineer and Site Architect profiles, scoped staff commercial paths and consolidated/project-specific customer statement selection. Public price masking remains in effect, with a manual indicative calculator. Restored backup evidence and open scope are recorded in implementation-status.md.
