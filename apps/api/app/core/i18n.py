"""Minimal server-side i18n for API messages (sq = default, en)."""

from typing import Any

SUPPORTED_LOCALES = ("sq", "en")

MESSAGES: dict[str, dict[str, str]] = {
    "auth.invalid_credentials": {
        "sq": "Email ose fjalëkalim i pasaktë.",
        "en": "Invalid email or password.",
    },
    "auth.not_authenticated": {"sq": "Nuk jeni i identifikuar.", "en": "Not authenticated."},
    "auth.forbidden": {
        "sq": "Nuk keni leje për këtë veprim.",
        "en": "You do not have permission for this action.",
    },
    "project.not_found": {"sq": "Projekti nuk u gjet.", "en": "Project not found."},
    "project.slug_taken": {
        "sq": "Ky adresim (slug) përdoret nga një projekt tjetër.",
        "en": "This slug is already used by another project.",
    },
    "document.not_shareable": {
        "sq": "Dokumenti nuk i përket asnjë klienti, ndaj nuk mund të ndahet.",
        "en": "The document does not belong to a customer, so it cannot be shared.",
    },
    "unit.not_found": {"sq": "Njësia nuk u gjet.", "en": "Unit not found."},
    "unit.not_available": {
        "sq": "Njësia nuk është e disponueshme për rezervim.",
        "en": "The unit is not available for reservation.",
    },
    "reservation.not_found": {"sq": "Rezervimi nuk u gjet.", "en": "Reservation not found."},
    "reservation.not_active": {
        "sq": "Rezervimi nuk është aktiv.",
        "en": "The reservation is not active.",
    },
    "customer.duplicate_identity": {
        "sq": "Ky identifikues i përket një klienti ekzistues. Kontrollo kartelën.",
        "en": "This identifier belongs to an existing customer. Review the customer record.",
    },
    "payment.idempotency_conflict": {
        "sq": "Ky identifikues pagese u përdor me të dhëna të tjera.",
        "en": "This payment key was already used with different payment details.",
    },
    "report.mixed_currency": {
        "sq": "Zgjidh një fushë me një monedhë të vetme.",
        "en": "Choose a report scope containing a single currency.",
    },
    "customer.not_found": {"sq": "Klienti nuk u gjet.", "en": "Customer not found."},
    "validation.reason_required": {
        "sq": "Arsyeja është e detyrueshme.",
        "en": "A reason is required.",
    },
    "unit.stale": {
        "sq": "Njësia u ndryshua nga një përdorues tjetër. Rifreskoni dhe provoni përsëri.",
        "en": "The unit was changed by another user. Refresh and try again.",
    },
    "unit.not_available_for_sale": {
        "sq": "Njësia nuk mund të shitet: është e rezervuar për një klient tjetër ose e shitur.",
        "en": "The unit cannot be sold: it is reserved for another customer or already sold.",
    },
    "unit.not_blockable": {
        "sq": "Vetëm njësitë e lira mund të bllokohen.",
        "en": "Only available units can be blocked.",
    },
    "unit.not_blocked": {"sq": "Njësia nuk është e bllokuar.", "en": "The unit is not blocked."},
    "unit.merge_count": {
        "sq": "Zgjidhni të paktën dy njësi për t'i bashkuar.",
        "en": "Choose at least two units to merge.",
    },
    "unit.merge_scope": {
        "sq": "Bashkohen vetëm njësi të të njëjtit objekt, kat, hyrje dhe monedhë.",
        "en": "Only units of the same building, floor, entrance and currency can be merged.",
    },
    "unit.not_merged": {
        "sq": "Kjo njësi nuk është krijuar nga bashkimi i njësive të tjera.",
        "en": "This unit was not created by merging other units.",
    },
    "reservation.extend_limit": {
        "sq": "Rezervimi nuk mund të zgjatet përtej 90 ditëve gjithsej.",
        "en": "A reservation cannot be extended beyond 90 days in total.",
    },
    "sale.not_found": {"sq": "Shitja nuk u gjet.", "en": "Sale not found."},
    "sale.invalid_state": {
        "sq": "Ky veprim nuk lejohet në gjendjen aktuale të shitjes.",
        "en": "This action is not allowed in the sale's current state.",
    },
    "sale.invalid_plan": {
        "sq": "Plani i pagesave është i pavlefshëm.",
        "en": "The payment plan is invalid.",
    },
    "contract.not_found": {"sq": "Kontrata nuk u gjet.", "en": "Contract not found."},
    "contract.invalid_state": {
        "sq": "Kontrata nuk mund të ndryshohet në këtë gjendje.",
        "en": "The contract cannot be changed in this state.",
    },
    "installment.not_found": {"sq": "Kësti nuk u gjet.", "en": "Installment not found."},
    "payment.exceeds_balance": {
        "sq": "Shuma e kalon detyrimin e mbetur të shitjes.",
        "en": "The amount exceeds the sale's outstanding balance.",
    },
    "payment.bank_reference_required": {
        "sq": "Për pagesat bankare referenca e transferimit është e detyrueshme.",
        "en": "A bank transfer reference is required for bank payments.",
    },
    "receipt.not_found": {"sq": "Arkëtimi nuk u gjet.", "en": "Receipt not found."},
    "receipt.already_reversed": {
        "sq": "Ky arkëtim është anuluar tashmë.",
        "en": "This receipt has already been reversed.",
    },
    "receipt.not_reversible": {
        "sq": "Vetëm pagesat mund të anulohen.",
        "en": "Only payments can be reversed.",
    },
    "design.not_found": {"sq": "Kërkesa nuk u gjet.", "en": "Design request not found."},
    "design.invalid_transition": {
        "sq": "Ky ndryshim statusi nuk lejohet.",
        "en": "This status change is not allowed.",
    },
    "user.not_found": {"sq": "Përdoruesi nuk u gjet.", "en": "User not found."},
    "user.email_taken": {
        "sq": "Ky email përdoret nga një llogari tjetër.",
        "en": "This email is already used by another account.",
    },
    "user.cannot_change_self": {
        "sq": "Nuk mund të çaktivizoni ose ulni rolin e llogarisë suaj.",
        "en": "You cannot deactivate or demote your own account.",
    },
    "notification.not_found": {"sq": "Njoftimi nuk u gjet.", "en": "Notification not found."},
    "pricing.invalid": {
        "sq": "Çmimi për m² ose sipërfaqja kontraktuale është e pavlefshme.",
        "en": "The price per m² or the contractual area is invalid.",
    },
    "pricing.total_mismatch": {
        "sq": "Totali i dërguar nuk përputhet me sipërfaqen × çmimin për m².",
        "en": "The submitted total does not match area × price per m².",
    },
    "pricing.approval_required": {
        "sq": "Zbritja kalon pragun e lejuar dhe kërkon miratimin e menaxherit.",
        "en": "The discount exceeds the allowed threshold and needs manager approval.",
    },
    "pricing.no_pending_approval": {
        "sq": "Ky rezervim nuk ka zbritje në pritje miratimi.",
        "en": "This reservation has no discount awaiting approval.",
    },
    "pricing.self_approval": {
        "sq": "Nuk mund të miratoni zbritjen tuaj.",
        "en": "You cannot approve your own discount.",
    },
    "auth.mfa_invalid": {
        "sq": "Kodi MFA është i pavlefshëm ose është përdorur.",
        "en": "Invalid or previously used MFA code.",
    },
    "auth.mfa_required": {"sq": "Aktivizoni MFA për të hyrë.", "en": "Enroll in MFA to sign in."},
    "auth.mfa_enrolled": {"sq": "MFA është aktive.", "en": "MFA is already enabled."},
    "auth.mfa_unconfigured": {
        "sq": "Administratori duhet të konfigurojë çelësin MFA.",
        "en": "The administrator must configure the MFA encryption key.",
    },
    "pdf.unsupported": {
        "sq": "Ky vizatim nuk konvertohet saktë në PDF. Ngarkoni një PDF origjinal.",
        "en": "This drawing cannot be converted to PDF faithfully. Upload an original PDF.",
    },
    "import.invalid_file": {
        "sq": "Skedari nuk është një fletë XLSX/CSV e vlefshme sipas shabllonit.",
        "en": "The file is not a valid XLSX/CSV workbook in the template format.",
    },
    "import.not_found": {"sq": "Importi nuk u gjet.", "en": "Import not found."},
    "import.state": {
        "sq": "Ky import është aplikuar ose anuluar tashmë.",
        "en": "This import has already been applied or cancelled.",
    },
    "import.has_errors": {
        "sq": "Korrigjoni gabimet e validimit para konfirmimit.",
        "en": "Fix the validation errors before confirming.",
    },
    "template.invalid": {
        "sq": "Shablloni duhet të jetë DOCX i vlefshëm me fusha të njohura.",
        "en": "The template must be a valid DOCX with supported placeholders.",
    },
    "document.infected": {
        "sq": "Skedari u refuzua nga kontrolli i sigurisë.",
        "en": "The file was rejected by the security scan.",
    },
    "asset.video_codec": {
        "sq": "Videoja duhet të jetë MP4 me kodek të mbështetur nga shfletuesit (H.264/AV1/VP9).",
        "en": "The video must be an MP4 with a browser-supported codec (H.264/AV1/VP9).",
    },
    "asset.mapping": {
        "sq": "Kontrolloni objektin e lidhur dhe pikat e poligonit.",
        "en": "Check the linked entity and polygon vertices.",
    },
    "asset.coverage": {
        "sq": "Hartëzimi i pamjes duhet të jetë i plotë ose të ketë përjashtime të miratuara.",
        "en": "Complete the view mapping or record authorized exclusions before publishing.",
    },
    "asset.configuration": {
        "sq": "Konfigurimi i arkitekturës nuk përputhet me skemën ose projektin.",
        "en": "The architectural configuration does not match the schema or project.",
    },
    "asset.checksum": {
        "sq": "Skedari burim nuk përputhet me gjurmën e regjistruar.",
        "en": "The source file does not match its registered checksum.",
    },
    "asset.technical_review": {
        "sq": "Ky revizion kërkon vendimin e një inxhinieri të autorizuar.",
        "en": "This revision requires a decision from an assigned engineer.",
    },
    "asset.release": {
        "sq": "Lëshimi kërkon një version të miratuar dhe një marrës të caktuar në projekt.",
        "en": "Release requires an approved version and an authorized project recipient.",
    },
    "asset.design_link": {
        "sq": "Referencat duhet t’i përkasin së njëjtës njësi dhe kërkesë të projektimit.",
        "en": "The references must belong to the same unit and design request.",
    },
    "asset.document_purpose": {
        "sq": "Kontrolloni destinacionin dhe lidhjen me versionin e saktë të planit.",
        "en": "Check the document purpose and its link to the exact drawing version.",
    },
    "asset.album_floor_plan": {
        "sq": "Ky kat nuk ka plan kati në draft. Ngarkoni planimetrinë e katit (PDF, SVG ose "
        "imazh) bashkë me faqet e albumit.",
        "en": "This floor has no draft floor plan. Upload the floor plan (PDF, SVG or image) "
        "together with the album pages.",
    },
    "asset.album_source": {
        "sq": "Nuk u gjet asnjë faqe albumi me skicën e pozicionimit për këtë kat. Ngarkoni "
        "PDF-në e albumit të një apartamenti të katit (si bashkëngjitje e njësisë).",
        "en": "No sales-album page with a key plan was found for this floor. Upload the album "
        "PDF of one of the floor's apartments (as a unit attachment).",
    },
    "asset.svg_import": {
        "sq": "Importi i gjeometrisë kërkon një draft SVG me hartëzim.",
        "en": "Geometry import requires an editable mapped SVG draft.",
    },
    "asset.self_approval": {
        "sq": "Kërkohet miratimi nga një person tjetër i autorizuar.",
        "en": "Another authorized reviewer must approve this asset.",
    },
    "asset.direct_publish": {
        "sq": "Ky material kalon gjithmonë nga rishikimi: dërgojeni për miratim.",
        "en": "This material always goes through review: submit it for approval.",
    },
    "asset.version": {
        "sq": "Hapni një draft aktual për redaktim.",
        "en": "Open a current draft to edit this asset.",
    },
    "asset.review_required": {
        "sq": "Publikimi bëhet vetëm pas rishikimit: dërgojeni draftin për miratim.",
        "en": "Publication happens through review only: submit the draft for approval.",
    },
    "asset.alignment": {
        "sq": (
            "Ky skedar zëvendëson një vizatim të publikuar: konfirmoni që çdo poligon u "
            "kontrollua mbi burimin e ri (rivizatojini kur dimensionet ndryshojnë)."
        ),
        "en": (
            "This file replaces a published drawing: confirm every polygon was checked "
            "against the new source (redraw them when the dimensions changed)."
        ),
    },
    "asset.in_use": {
        "sq": "Ky dokument burim përdoret nga një aset i publikuar dhe nuk mund të arkivohet.",
        "en": "This source document is used by a published asset and cannot be archived.",
    },
    "document.role_type": {
        "sq": "Roli juaj nuk mund të ngarkojë këtë lloj dokumenti.",
        "en": "Your role cannot upload this document type.",
    },
    "request.agreement_required": {
        "sq": "Plotësoni çmimin për m², datën e pagesës bankare dhe shënimin e marrëveshjes.",
        "en": "Enter the agreed price per m², bank payment due date and agreement note.",
    },
    "request.invalid_transition": {
        "sq": "Ky ndryshim statusi nuk lejohet.",
        "en": "This status change is unavailable.",
    },
    "schedule.empty": {
        "sq": "Plani i pagesave është bosh.",
        "en": "The payment schedule is empty.",
    },
    "schedule.negative": {
        "sq": "Shumat duhet të jenë pozitive.",
        "en": "Amounts must be positive.",
    },
    "schedule.total_mismatch": {
        "sq": "Shuma e kësteve duhet të jetë e barabartë me vlerën e marrëveshjes.",
        "en": "The installments must add up to the agreement value.",
    },
    "schedule.method_mismatch": {
        "sq": "Këstet duhet të përdorin mënyrën e zgjedhur të shlyerjes.",
        "en": "Installments must use the selected settlement method.",
    },
    "schedule.split_mismatch": {
        "sq": "Shumat bankë/cash/kompensim nuk përputhen me këstet ose totalin.",
        "en": "The bank/cash/clearing amounts do not match the installments or the total.",
    },
    "reservation.no_terms": {
        "sq": "Rezervimi nuk ka kushte të negociuara.",
        "en": "The reservation has no negotiated terms.",
    },
    "installment.not_clearing": {
        "sq": "Ky këst nuk është kompensim i hapur.",
        "en": "This installment is not an open clearing installment.",
    },
    "payment.clearing_not_collection": {
        "sq": "Kompensimi nuk regjistrohet si arkëtim cash/bankë.",
        "en": "Clearing compensation is not recorded as a cash/bank collection.",
    },
    "payment.cash_limit": {
        "sq": "Shuma e kalon limitin e konfiguruar për pagesat cash.",
        "en": "The amount exceeds the configured cash payment limit.",
    },
    "sale.use_revocation": {
        "sq": "Shitja ka kontratë të nënshkruar: përdorni procedurën e revokimit.",
        "en": "The sale has a signed contract: use the revocation procedure.",
    },
    "sale.refund_review_required": {
        "sq": "Ka arkëtime: konfirmoni rimbursimin/kompensimin para lirimit të njësisë.",
        "en": "Collections exist: confirm refunds/compensation before releasing the unit.",
    },
    "contract.invalid_type": {
        "sq": "Lloj kontrate i pavlefshëm për këtë veprim.",
        "en": "Invalid contract type for this action.",
    },
    "contract.use_approval": {
        "sq": "Revokimi aktivizohet vetëm me miratim.",
        "en": "A revocation becomes effective only through approval.",
    },
    "contract.revocation_pending": {
        "sq": "Ka tashmë një revokim në pritje.",
        "en": "A revocation is already pending.",
    },
    "contract.self_approval": {
        "sq": "Revokimi duhet miratuar nga një person tjetër.",
        "en": "The revocation must be approved by another person.",
    },
    "contract.review_incomplete": {
        "sq": "Konfirmoni të gjitha kontrollet financiare para miratimit.",
        "en": "Confirm every financial review item before approving.",
    },
    "note.not_found": {
        "sq": "Shënimi nuk u gjet.",
        "en": "Note not found.",
    },
    "document.not_found": {
        "sq": "Dokumenti nuk u gjet.",
        "en": "Document not found.",
    },
    "document.too_large": {
        "sq": "Skedari është shumë i madh.",
        "en": "The file is too large.",
    },
    "document.invalid_type": {
        "sq": "Lejohen vetëm PDF, JPEG ose PNG me përmbajtje të vlefshme.",
        "en": "Only valid PDF, JPEG or PNG files are accepted.",
    },
    "document.no_owner": {
        "sq": "Dokumenti duhet të lidhet me një kontratë, klient, njësi ose marrëveshje.",
        "en": "A document must be linked to a contract, customer, unit or agreement.",
    },
    "document.invalid_state": {
        "sq": "Dokumenti nuk mund të ndryshohet në këtë gjendje.",
        "en": "The document cannot be changed in this state.",
    },
    "document.not_available": {
        "sq": "Dokumenti nuk është i disponueshëm (në karantinë ose i refuzuar).",
        "en": "The document is not available (quarantined or rejected).",
    },
    "document.integrity": {
        "sq": "Kontrolli i integritetit të skedarit dështoi.",
        "en": "File integrity check failed.",
    },
    "document.scanner_unavailable": {
        "sq": "Skaneri antivirus nuk është i disponueshëm.",
        "en": "The antivirus scanner is unavailable.",
    },
    "clearing.not_found": {
        "sq": "Marrëveshja e kompensimit nuk u gjet.",
        "en": "Clearing agreement not found.",
    },
    "clearing.invalid": {
        "sq": "Të dhëna të pavlefshme për marrëveshjen.",
        "en": "Invalid agreement data.",
    },
    "clearing.units_and_items_required": {
        "sq": "Shtoni të paktën një njësi dhe një zë kompensimi.",
        "en": "Add at least one unit and one compensation item.",
    },
    "clearing.duplicate_unit": {
        "sq": "E njëjta njësi është shtuar dy herë.",
        "en": "The same unit was added twice.",
    },
    "clearing.unit_other_project": {
        "sq": "Njësia nuk i përket projektit të marrëveshjes.",
        "en": "The unit does not belong to the agreement's project.",
    },
    "clearing.unit_not_available": {
        "sq": "Njësia është e rezervuar, e shitur ose e caktuar në kompensim.",
        "en": "The unit is reserved, sold or already allocated to clearing.",
    },
    "clearing.invalid_transition": {
        "sq": "Ky ndryshim statusi nuk lejohet.",
        "en": "This status change is not allowed.",
    },
    "clearing.self_approval": {
        "sq": "Marrëveshja duhet miratuar nga një person tjetër.",
        "en": "The agreement must be approved by another person.",
    },
    "clearing.has_settlements": {
        "sq": "Marrëveshja ka shlyerje të regjistruara dhe nuk mund të anulohet.",
        "en": "The agreement has recorded settlements and cannot be cancelled.",
    },
    "clearing.not_active": {
        "sq": "Marrëveshja nuk është aktive.",
        "en": "The agreement is not active.",
    },
    "clearing.exceeds_remaining": {
        "sq": "Shuma e kalon mbetjen e marrëveshjes.",
        "en": "The amount exceeds the agreement's remaining balance.",
    },
    "clearing.item_not_found": {
        "sq": "Zëri i kompensimit nuk u gjet.",
        "en": "Compensation item not found.",
    },
    "clearing.method_required": {
        "sq": "Zgjidhni CASH ose BANKË për pagesën e diferencës.",
        "en": "Choose CASH or BANK for the difference payment.",
    },
    "clearing.settlement_not_found": {
        "sq": "Shlyerja nuk u gjet.",
        "en": "Settlement not found.",
    },
    "integration.not_found": {
        "sq": "Dokumenti i sinkronizimit nuk u gjet.",
        "en": "Sync document not found.",
    },
    "integration.invalid_state": {
        "sq": "Ky veprim nuk lejohet në këtë gjendje sinkronizimi.",
        "en": "This action is not allowed in this sync state.",
    },
    "integration.verify_first": {
        "sq": "Gjendja në Alpha është e paqartë: verifikojeni para ridërgimit.",
        "en": "The Alpha state is uncertain: verify it before resending.",
    },
    "integration.code_taken": {
        "sq": "Ky kod Alpha është caktuar për një klient tjetër.",
        "en": "This Alpha code is mapped to another customer.",
    },
    "integration.disabled": {
        "sq": "Integrimi Alpha është i çaktivizuar.",
        "en": "The Alpha integration is disabled.",
    },
    "report.not_found": {
        "sq": "Raporti nuk u gjet.",
        "en": "Report not found.",
    },
    "report.customer_required": {
        "sq": "Zgjidhni klientin për pasqyrën.",
        "en": "Select a customer for the statement.",
    },
    "structure.invalid": {
        "sq": "Të dhënat nuk janë të vlefshme.",
        "en": "The data is not valid.",
    },
    "structure.unit_in_use": {
        "sq": "Njësia ka histori rezervimi, shitjeje ose kompensimi ose nuk është e lirë/e "
        "bllokuar: nuk mund të arkivohet.",
        "en": "The unit has reservation, sale or clearing history or is not available/blocked: "
        "it cannot be archived.",
    },
    "structure.unit_merged": {
        "sq": 'Kjo njësi është bashkuar në një njësi tjetër. Përdorni "Ndaj" te njësia e bashkuar.',
        "en": 'This unit was merged into another unit. Use "Split" on the merged unit.',
    },
    "structure.has_units": {
        "sq": "Ka ende njësi aktive këtu. Arkivo ose zhvendos njësitë fillimisht.",
        "en": "There are still active units here. Archive or move the units first.",
    },
    "structure.parent_archived": {
        "sq": "Elementi prind është i arkivuar. Riktheje atë fillimisht.",
        "en": "The parent item is archived. Restore it first.",
    },
    "building.not_found": {"sq": "Objekti nuk u gjet.", "en": "Building not found."},
    "floor.not_found": {"sq": "Kati nuk u gjet.", "en": "Floor not found."},
    "entrance.not_found": {"sq": "Hyrja nuk u gjet.", "en": "Entrance not found."},
}


def negotiate_locale(accept_language: str | None, default: str = "sq") -> str:
    if not accept_language:
        return default
    for part in accept_language.split(","):
        tag = part.split(";")[0].strip().lower()[:2]
        if tag in SUPPORTED_LOCALES:
            return tag
    return default


def t(key: str, locale: str = "sq") -> str:
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    return entry.get(locale) or entry["sq"]


# Row-level validation issues shared by the inventory import and manual authoring
# (app/modules/catalog/structure.py). Parameters are filled with str.format.
ISSUES: dict[str, dict[str, str]] = {
    "required": {"sq": "Vlera është e detyrueshme.", "en": "A value is required."},
    "invalid_decimal": {
        "sq": "„{value}” nuk është numër dhjetor i vlefshëm.",
        "en": "“{value}” is not a valid decimal number.",
    },
    "too_precise": {
        "sq": "„{value}” ka më shumë se {places} shifra dhjetore (nuk rrumbullakoset).",
        "en": "“{value}” has more than {places} decimal places (it is never rounded).",
    },
    "range": {
        "sq": "„{value}” është jashtë kufijve të lejuar.",
        "en": "“{value}” is out of the allowed range.",
    },
    "too_long": {"sq": "Shumë i gjatë (maksimumi {max} karaktere).", "en": "Too long (max {max})."},
    "invalid_int": {
        "sq": "„{value}” nuk është nivel kati i vlefshëm (-10 deri 200).",
        "en": "“{value}” is not a valid floor level (-10 to 200).",
    },
    "invalid_enum": {
        "sq": "„{value}” nuk është vlerë e lejuar.",
        "en": "“{value}” is not an allowed value.",
    },
    "exists": {
        "sq": "„{value}” ekziston tashmë.",
        "en": "“{value}” already exists.",
    },
    "unknown_parent": {
        "sq": "„{value}” nuk ekziston në këtë objekt.",
        "en": "“{value}” does not exist in this building.",
    },
    "archived": {
        "sq": "„{value}” është i arkivuar.",
        "en": "“{value}” is archived.",
    },
    "net_above_gross": {
        "sq": "Sipërfaqja neto është më e madhe se bruto.",
        "en": "Net area is larger than gross area.",
    },
    "rounded": {
        "sq": "Çmimi {exact} u rrumbullakos në {price}.",
        "en": "Price {exact} rounded to {price}.",
    },
    "status_requires_migration": {
        "sq": "Njësitë e reja krijohen vetëm si LIRË ose E BLLOKUAR ({value} nuk lejohet).",
        "en": "New units start AVAILABLE or BLOCKED only ({value} is not allowed).",
    },
    "locked_unit": {
        "sq": "Njësia {value} është {status}: fushat e saj nuk mund të ndryshohen ({fields}).",
        "en": "Unit {value} is {status}: its fields cannot be changed ({fields}).",
    },
}

FIELDS: dict[str, dict[str, str]] = {
    "project_code": {"sq": "Kodi i projektit", "en": "Project code"},
    "building_code": {"sq": "Objekti", "en": "Building"},
    "entrance_code": {"sq": "Hyrja", "en": "Entrance"},
    "floor_level": {"sq": "Kati", "en": "Floor"},
    "unit_code": {"sq": "Kodi i njësisë", "en": "Unit code"},
    "name_sq": {"sq": "Emri (shqip)", "en": "Name (Albanian)"},
    "name_en": {"sq": "Emri (anglisht)", "en": "Name (English)"},
    "city": {"sq": "Qyteti", "en": "City"},
    "address": {"sq": "Adresa", "en": "Address"},
    "latitude": {"sq": "Gjerësia gjeografike", "en": "Latitude"},
    "longitude": {"sq": "Gjatësia gjeografike", "en": "Longitude"},
    "status": {"sq": "Statusi", "en": "Status"},
    "property_type": {"sq": "Lloji i pronës", "en": "Property type"},
    "typology": {"sq": "Tipologjia", "en": "Typology"},
    "net_area": {"sq": "Sipërfaqja neto", "en": "Net area"},
    "gross_area": {"sq": "Sipërfaqja bruto", "en": "Gross area"},
    "contract_area": {"sq": "Sipërfaqja kontraktuale", "en": "Contract area"},
    "orientation": {"sq": "Orientimi", "en": "Orientation"},
    "currency": {"sq": "Monedha", "en": "Currency"},
    "pricing_method": {"sq": "Metoda e çmimit", "en": "Pricing method"},
    "price_per_m2": {"sq": "Çmimi për m²", "en": "Price per m²"},
    "fixed_price": {"sq": "Çmimi fiks", "en": "Fixed price"},
    "notes": {"sq": "Shënime", "en": "Notes"},
}


def issue_text(issue: dict[str, Any], locale: str = "sq") -> str:
    """Localised "Field: message" for one validation issue."""
    lang = locale if locale in SUPPORTED_LOCALES else "sq"
    entry = ISSUES.get(issue.get("code", ""))
    params = {k: "" if v is None else v for k, v in (issue.get("params") or {}).items()}
    try:
        text = entry[lang].format(**params) if entry else str(issue.get("code"))
    except (KeyError, IndexError, ValueError):
        text = entry[lang] if entry else str(issue.get("code"))
    label = FIELDS.get(issue.get("field", ""), {}).get(lang)
    return f"{label}: {text}" if label else text
