# Messaj Construction — Fjalori, proceset e biznesit dhe funksionalitetet

> Dokument referimi për ekipin (zhvillues, analistë, testues, përdorues kyç). Përshkruan **si funksionon sistemi sot**, sipas kodit (`apps/api/app`) dhe dokumentacionit në `docs/`. Kur kodi dhe një dokument i vjetër nuk përputhen, ka vlerë kodi. Përditësoje këtë dokument në të njëjtin ndryshim me kodin që prek një proces.

**Si lexohet:**
- **Pjesa 1, Fjalori:** çfarë quhet secili koncept dhe si dallon nga konceptet e afërta.
- **Pjesa 2, Proceset:** si lidhen konceptet, hap pas hapi, me statuset.
- **Pjesa 3, Funksionalitetet:** çfarë bën sistemi në secilin proces, kush e bën dhe ku ndodhet në kod.

Për flow-et e plota sipas rolit, shih [rolet-dhe-flow-et.md](rolet-dhe-flow-et.md).

Emrat teknikë (statuset, lejet) jepen në `kod`, sepse kështu shfaqen në API, në databazë dhe në raporte.

---

## Pjesa 1 — Fjalori

### 1.1 Organizata dhe struktura e pronës

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Messaj Construction (Organizata)** | Një organizatë e vetme operative. Puna organizohet sipas projekteve, jo sipas kompanive (FR-045, ADR 0007). | **Kompania** (`Company`): ruan vetëm të dhëna ligjore/kontabël, nuk është kontekst pune. |
| **Projekti** (`Project`) | Një zhvillim ndërtimor, p.sh. një kompleks. Ka emër dygjuhësh, vendndodhje, media, cilësime publike dhe status. | **Ndërtesa**: një projekt ka një ose disa ndërtesa. |
| **Statusi i projektit** | `PLANNING` (në planifikim) → `IN_SALES` (në shitje) → `COMPLETED` (përfunduar) → `ARCHIVED` (arkivuar). | Statusi i njësisë. |
| **Ndërtesa / Objekti** (`Building`) | Një ndërtesë brenda projektit. Në kërkesat e klientit quhet "objekt". | |
| **Hyrja / Seksioni** (`Entrance`) | Një shkallë ose hyrje brenda ndërtesës. Është opsionale. | **Kati**: hyrja dhe kati duhet t'i përkasin së njëjtës ndërtesë, dhe databaza e kontrollon këtë. |
| **Kati** (`Floor`) | Një nivel i ndërtesës. Lidhet me fasadën përmes një poligoni. | |
| **Njësia** (`Unit`) | Çdo pjesë që shitet: apartament, ambient tregtar, parkim, garazh, depo ose tjetër (`unit_type`). Kodi i saj është unik brenda ndërtesës, p.sh. `A-3.04`. | **Prona e klientit**: një njësi bëhet pronë e klientit vetëm përmes një shitjeje. |
| **Hierarkia** | `Projekt → Ndërtesë → (Hyrje) → Kat → Njësi`. Projekti i njësisë nxirret gjithmonë nga kjo zinxhir (ADR 0008). | |
| **Krijimi manual (hap pas hapi)** | Ndërtimi i hierarkisë nga faqja **Struktura e projektit**, një element në një kohë, në vend të importit Excel. Përdor të njëjtat rregulla validimi si importi (ADR 0014). | **Importi**: ngarkon gjithë hierarkinë njëherësh nga Excel. |
| **Kodi natyror** | Kodi që identifikon një element brenda prindit: kodi i projektit, kodi i ndërtesës në projekt, kodi i hyrjes në ndërtesë, niveli i katit në ndërtesë, kodi i njësisë në ndërtesë. Nuk ndryshohet pas krijimit, sepse importi e përdor për të gjetur elementin. | Emri ose emërtimi, që mund të ndryshohen lirisht. |
| **Arkivimi** (`is_archived`) | Heqja e kontrolluar e një ndërtese, hyrjeje, kati ose njësie. Asgjë nuk fshihet: elementi fshihet nga inventari, shitjet dhe website-i dhe mbetet në historik. Njësia arkivohet vetëm nëse nuk ka pasur kurrë rezervim, shitje ose klering; kati/hyrja/ndërtesa vetëm nëse nuk kanë njësi aktive. **Rikthimi** e bën sërish aktiv. | Statusi `BLOCKED`: njësia e bllokuar mbetet në inventar. |
| **Njësi e kyçur** | Njësi `RESERVED`, `CONTRACTED`, `SOLD` ose `CLEARING`. Të dhënat e saj nuk ndryshohen as nga importi, as manualisht. | |
| **Historiku i ndryshimeve** | Lista nga regjistri i auditimit: kush, kur, çfarë ndryshoi (para → pas) dhe arsyeja, për projektin, ndërtesat, hyrjet, katet, njësitë dhe dokumentet e projektit. | |
| **Tipologjia** | Përbërja e apartamentit, p.sh. `1+1` ose `2+1`. Kërkesat dallojnë tipologjinë origjinale, të modifikuar dhe zyrtare (FR-032, pjesërisht e implementuar). | **Lloji i njësisë** (`unit_type`). |
| **Sipërfaqja neto / bruto** | `net_area` është sipërfaqja e brendshme, `gross_area` sipërfaqja me muret dhe pjesët e përbashkëta. | **Sipërfaqja e kontratës** (`contract_area`): është sipërfaqja mbi të cilën llogaritet çmimi. Nëse mungon, përdoret sipërfaqja e faturueshme e njësisë. |
| **Çmimi i listës** (`list_price`) | Çmimi zyrtar i njësisë në inventar, i ndryshueshëm vetëm me lejen `prices:write`. | **Çmimi i negociuar** dhe **vlera e marrëveshjes**. |

### 1.2 Statuset e njësisë (inventari)

| Statusi | Kuptimi | Si hyn | Si del |
|---|---|---|---|
| `AVAILABLE` (e lirë) | Mund të rezervohet, të shitet ose të jepet me klering. | Krijim/import, lirim rezervimi, skadim, lirim pas revokimit, anulim kleringu | Rezervim, shitje direkte, klering, bllokim |
| `RESERVED` (e rezervuar) | Ka **një** rezervim aktiv. Mund t'i shitet vetëm klientit që e ka rezervuar. | Rezervim | Shitje (rezervimi bëhet `CONVERTED`), lirim, skadim |
| `CONTRACTED` (me kontratë) | Ka një shitje me kontratë të nënshkruar. | Nënshkrimi i parë i kontratës | Pagim i plotë/dorëzim (`SOLD`), revokim + lirim |
| `SOLD` (e shitur) | Shitja është paguar plotësisht ose është dorëzuar. | Përfundimi i shitjes | (vetëm lirim i kontrolluar pas revokimit) |
| `BLOCKED` (e bllokuar) | E mbajtur nga menaxhimi, nuk del në shitje. | `units:block` | `unblock` |
| `CLEARING` (në klering) | E dhënë një partneri me marrëveshje kompensimi. | Krijimi i marrëveshjes së kleringut, që në fazën DRAFT | Anulimi i kleringut, para çdo shlyerjeje |

### 1.3 Klienti dhe CRM

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Klienti** (`Customer`) | Një person (`PERSON`) ose kompani (`COMPANY`) me kontakte, gjuhë të preferuar dhe historik. Është **global** për gjithë Messaj-n dhe mund të ketë prona në disa projekte (ADR 0009). | **Përdoruesi** (`User`): llogari hyrjeje. Një klient mund të ketë llogari portali me rolin `CUSTOMER`. |
| **Aktiviteti i klientit** | Historiku i kontaktit: `NOTE`, `CALL`, `EMAIL`, `MEETING`, `VISIT`. | **Shënimi** (`EntityNote`): lidhet me një rezervim, shitje, kontratë etj. |
| **Kartela e klientit / Pasqyra** (`statement`) | Pamje e plotë e klientit: pronat, kontratat, pagesat dhe detyrimet. Mund të jetë e konsoliduar ose e filtruar sipas projektit (FR-021). | **Kartela në Alpha**: kartela kontabël, e cila vetëm krahasohet (FR-046). |
| **Dyfishimi i klientit** | Nëse numri i identifikimit (i normalizuar) është i njëjtë, krijimi refuzohet për rishikim. Përputhja vetëm sipas emrit/email-it është sugjerim dhe kërkon vendim njerëzor. | |
| **Agjenti i shitjes** | Përdoruesi përgjegjës për rezervimin ose shitjen (`agent_id`). | |

### 1.4 Rezervimi dhe çmimi

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Rezervimi** (`Reservation`) | Mbajtje e përkohshme e një njësie për një klient, me afat skadimi. Për njësi mund të ketë **vetëm një** rezervim aktiv. | **Kërkesa për rezervim**: kërkesë nga portali ose website-i, e cila **nuk** e prek inventarin derisa të miratohet. |
| **Statuset e rezervimit** | `ACTIVE` (aktiv), `CONVERTED` (u kthye në shitje), `EXPIRED` (skadoi automatikisht), `RELEASED` (u lirua me dorë, me arsye), `CANCELLED` (u anulua). | |
| **Afati i rezervimit / Release Date** | `expires_at`. Parazgjedhja është `RESERVATION_DEFAULT_DAYS` (7 ditë). Gjatësia totale nuk mund të kalojë **90 ditë**. | |
| **Pre-Release / Paralajmërimi** | Njoftim `RESERVATION_WARNING_DAYS` (2 ditë) para skadimit, që përgjegjësi të zgjasë ose të lirojë njësinë (FR-044). | |
| **Zgjatja** | Shtyrja e afatit me arsye të detyrueshme (`reservations:extend`). | **Lirimi** (`reservations:release`): mbyll rezervimin dhe e kthen njësinë `AVAILABLE`. |
| **Skadimi** | Një punë automatike mbyll rezervimet aktive me afat të kaluar (`EXPIRED`, arsyeja `expired`). | |
| **Kushtet e negociuara** | Fotografia e marrëveshjes, e ruajtur në rezervim: sipërfaqja e kontratës, çmimi i listës, **çmimi i negociuar për m²**, vlera totale, zbritja, mënyra e shlyerjes dhe plani i kësteve (FR-014). | |
| **Çmimi i negociuar për m²** | Çmimi i rënë dakord për m². `vlera e marrëveshjes = sipërfaqja e kontratës × çmimi/m²`. Serveri e rillogarit dhe refuzon çdo mospërputhje me UI-në. | Çmimi i listës për m² (`list_price / sipërfaqe`). |
| **Zbritja** | `çmimi i listës − vlera e marrëveshjes`, në shumë dhe në %. | |
| **Miratimi i zbritjes** | Nëse zbritja kalon `DISCOUNT_APPROVAL_THRESHOLD_PCT` (5%), rezervimi kalon në `approval_status = PENDING`. Menaxheri vendos `APPROVED` ose `REJECTED` (`pricing:approve`). Pa miratim nuk krijohet shitje. | |
| **Kapari / Depozita** | `deposit_amount`, shuma e paguar për të mbajtur rezervimin (opsionale). | Kësti i parë i planit. |
| **Kërkesa për rezervim** | Kërkesë e tipit `RESERVATION` nga klienti. Kur miratohet (`requests:approve`), krijohet rezervimi i vërtetë nën kyçje. | |

### 1.5 Shitja, kontrata dhe pagesat

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Shitja / Marrëveshja tregtare** (`Sale`) | Angazhimi tregtar i shitjes së një njësie te një klient. **Vlera e rënë dakord (`final_price`) ruhet vetëm këtu** dhe në raporte numërohet një herë. | **Kontrata**: dokumenti ligjor. Një shitje mund të ketë disa kontrata. |
| **Statuset e shitjes** | `DRAFT` (pa kontratë të nënshkruar) → `CONTRACTED` (kontrata e parë u nënshkrua) → `COMPLETED` (paguar plotësisht / dorëzuar). Statuse mbyllëse: `CANCELLED` (anuluar para nënshkrimit) dhe `REVOKED` (revokuar me marrëveshje revokimi). | |
| **Shitja direkte** | Shitje pa rezervim paraprak: `AVAILABLE → CONTRACTED`, me të njëjtën kyçje. | |
| **Konvertimi** | Rezervimi kthehet në shitje: kushtet dhe plani i kësteve kalojnë siç janë, dhe rezervimi bëhet `CONVERTED`. | |
| **Kontrata** (`Contract`) | Dokument ligjor i versionuar i një shitjeje (ose i një kleringu). Numrin e merr nga sekuenca, p.sh. `BON-YYYY-NNNN`. | **Shablloni i kontratës**: modeli DOCX nga gjenerohet kontrata. |
| **Llojet e kontratës** | `PROMISE`: kontratë premtimi / paraprake. `FINAL`: kontratë përfundimtare shitblerjeje. `AMENDMENT`: shtojcë, vetëm regjistrim, **nuk** e ndryshon vlerën. `REVOCATION`: marrëveshje revokimi. `CLEARING`: kontratë kleringu. | |
| **Statuset e kontratës** | `DRAFT` → `ISSUED` (e gjeneruar, pret firmë) → `SIGNED` (e nënshkruar). Të tjerat: `PENDING_APPROVAL` (revokim në pritje), `SUPERSEDED` (u zëvendësua nga version i ri para firmës), `FINALIZED` (premtimi u përmbush nga kontrata finale), `REVOKED`, `CANCELLED`, `VOID` (trashëgimi: kontratë e një shitjeje të anuluar). | |
| **Versioni i kontratës** | Rigjenerimi para firmës krijon version të ri. I vjetri mbetet `SUPERSEDED` dhe nuk mbishkruhet. | |
| **Nr. Rep. / Nr. Kol.** | Numri i repertorit dhe i koleksionit të noterit, plus të dhënat noteriale të kontratës (FR-016, `contracts:register`). Çdo ndryshim auditohet. | Numri i kontratës. |
| **Revokimi** | Zgjidhja e kontratës me marrëveshje. Kërkon arsye (≥ 5 karaktere), rishikim financiar dhe **miratim nga një person i dytë** (`contracts:revoke_request` ≠ `contracts:revoke_approve`). | **Anulimi i shitjes**: lejohet vetëm para se të ketë kontratë të nënshkruar. |
| **Lirimi pas revokimit** | Hap i veçantë dhe i audituar që e kthen njësinë `AVAILABLE`. Nëse janë arkëtuar para, kërkohet konfirmimi që rimbursimet janë zgjidhur. | |
| **Mënyra e shlyerjes** (`SettlementMethod`) | Si është rënë dakord të paguhet e gjithë vlera: `BANK`, `CASH`, `MIXED` (e kombinuar) ose `CLEARING` (FR-015). | **Mënyra e pagesës** e një kësti (`BANK`, `CASH`, `CLEARING`). |
| **Plani i kësteve** | Lista e kësteve (data, shuma, mënyra). Shuma duhet të jetë **e barabartë me vlerën totale deri në cent**. Te shlyerja me një mënyrë të vetme, të gjitha këstet përdorin atë mënyrë. | |
| **Kësti** (`Installment`) | Një detyrim me afat: `PENDING` (pa paguar), `PARTIAL` (paguar pjesërisht), `PAID` (paguar), `CANCELLED` (anuluar, p.sh. pas revokimit). Statusi **nxirret** nga arkëtimet, nuk vendoset me dorë. | **Arkëtimi**. |
| **Arkëtimi / Mandati** (`Receipt`) | Para të marra realisht, vetëm `CASH` ose `BANK`. Është **i pandryshueshëm** dhe nuk fshihet kurrë. | **Kësti** (detyrimi) dhe **kompensimi** (klering, jo para). |
| **Anulimi i arkëtimit** (`REVERSAL`) | Korrigjim me një rresht të ri negativ që i referohet origjinalit. Çdo arkëtim mund të anulohet vetëm një herë (`payments:correct`). | Fshirja, e cila nuk ekziston. |
| **Çelësi i idempotencës** | Kod unik për çdo pagesë: dy klikime ose një përsëritje nuk regjistrojnë dy herë. | |
| **Shpërndarja FIFO** | Arkëtimet neto mbulojnë këstet sipas radhës (`seq`). Këstet me klering nuk mbulohen me para. | |
| **Bilanci / Detyrimi i mbetur** | `vlera e shitjes − Σ arkëtimeve neto`. **Llogaritet**, nuk ruhet, ndaj nuk mund të dalë i gabuar. | |
| **Arkëtime të pritshme** | Këstet e papaguara, të ndara në bankë, cash dhe total (FR-018, FR-047). | **Arkëtime aktuale**: paratë e marra sipas datës. |
| **Vonesa** | Këst me afat të kaluar dhe bilanc > 0. | |
| **Kufiri cash për mandat** | `CASH_MAX_PER_RECEIPT`: shuma maksimale e një arkëtimi cash. Bosh do të thotë pa kufi. Vendoset sipas rregullave ligjore. | |

### 1.6 Kleringu (kompensimi)

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Kleringu / Marrëveshja e kompensimit** (`ClearingAgreement`) | Njësi të dhëna një partneri (kontraktor, furnitor) në këmbim të punimeve, materialeve ose shërbimeve (FR-025). Numri ka formatin `CLR-YYYY-NNNN`. | Shitja. Kleringu ka rrjedhën e vet dhe nuk krijon arkëtim. |
| **Statuset e kleringut** | `DRAFT` → `PENDING_APPROVAL` → `ACTIVE` → `PARTIALLY_SETTLED` → `FULLY_SETTLED`, plus `CANCELLED`. | |
| **Njësitë e kleringut** | Njësitë e përfshira, me vlerë të rënë dakord. Bllokohen (`CLEARING`) **që në DRAFT**, që askush të mos i shesë gjatë negocimit. | |
| **Zërat e kleringut** | Çfarë jep partneri: `CONSTRUCTION_WORKS` (punime), `MATERIALS` (materiale), `SUPPLIER_SERVICES`, `CONTRACTOR_SERVICES`, `OTHER`. | |
| **Diferenca** | Vlera e njësive minus vlera e zërave. Paguhet me para (`CASH`/`BANK`) nga pala përkatëse. | |
| **Shlyerja e kleringut** | `COMPENSATION`: punime ose mallra të dorëzuara dhe të verifikuara. `DIFFERENCE_PAYMENT`: pagesë e diferencës. `REVERSAL`: korrigjim. Kleringu bëhet `FULLY_SETTLED` vetëm kur janë shlyer të dyja. | **Kësti me klering i një shitjeje**: konfirmohet si i kompensuar dhe nuk krijon arkëtim. |
| **Rishitja / Kalimi i të drejtave** | Shitja e një njësie të kleringut te blerës tjetër (FR-036). Shih statusin te Pjesa 4. | |

### 1.7 Kërkesat e klientit (portal dhe website)

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Kërkesa e klientit** (`CustomerRequest`) | Çdo kërkesë nga portali ose website-i, me referencë `REQ-YYMMDD-XXXXXX`. | **Kërkesa për ndryshim planimetrie** (`DesignRequest`): rrjedhë e brendshme teknike. |
| **Llojet** | `RESERVATION`, `INFORMATION`, `VISIT`, `FOLLOW_UP`, `DESIGN_CHANGE`, `FINANCIAL`, `CONTRACT_DOCUMENT`, `ACCOUNT_SUPPORT`, `CONTACT` (forma publike, mund të jetë anonime). | |
| **Statuset** | `NEW` → `ASSIGNED` → `IN_PROGRESS` → `PENDING_APPROVAL` → `APPROVED` / `REJECTED` → `CLOSED`, ose `CANCELLED` (tërhequr nga klienti). | |
| **Radha e përbashkët** | Kërkesat e pacaktuara `NEW`, të cilat çdo agjent i sheh dhe mund t'i "marrë" (`claim`). Aktivizohet me `REQUESTS_SHARED_QUEUE`. | |
| **Rutimi** | Caktim automatik sipas projektit dhe llojit (`REQUEST_ROUTING`, ekrani Routing). Pa rutim, caktimi bëhet me dorë. | |
| **Kush i trajton** | Financiare: Admin, Financa. Ndryshim planimetrie: Admin, Arkitekt, Menaxher shitjesh. Mbështetje llogarie: Admin. Të tjerat: Admin, Menaxher, Agjent. | |
| **Riprodhimi i sigurt** (replay) | Nëse klienti e dërgon të njëjtën kërkesë dy herë (me të njëjtin çelës), kthehet kërkesa ekzistuese dhe nuk krijohet e dyta. Me përmbajtje të ndryshme refuzohet. | |
| **Të preferuarat** | Njësi të ruajtura nga klienti në portal. | |

### 1.8 Arkitektura, planimetritë dhe ndryshimet

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Aseti arkitekturor** (`ArchitecturalAsset`) | Çdo skedar teknik ose vizual: render, galeri, video, fasadë SVG, planimetri kati SVG, planimetri njësie, CAD (DWG/DXF), bashkëngjitje teknike. Ka versione dhe historik. | **Dokumenti**: dokumente të klientit/kontraktuale. Arkitekti nuk i sheh dokumentet. |
| **Statuset e publikimit** | `DRAFT` → `PENDING_REVIEW` → `PUBLISHED`. Të tjerat: `REJECTED`, `SUPERSEDED` (versioni i vjetër pas publikimit të ri), `ARCHIVED`. Versioni i publikuar mbetet në faqe derisa të miratohet zëvendësuesi. | |
| **Poligoni / Hartëzimi** | Forma në SVG që lidh një pjesë të vizatimit me një kat (në fasadë) ose me një njësi (në planimetri). Lejet: `architectural_assets:map`. | |
| **Trashëgimi gjeometrie** | Kopjimi i poligoneve nga një version në tjetrin (`inherit-geometry`). | |
| **Eksploruesi interaktiv** | Navigimi fasadë → kat → apartament me ngjyra sipas statusit (FR-019). Në website statusi është **neutral**: nuk tregon të shiturat/rezervuarat (FR-041). | |
| **Ilustrativ** | Asete demo të staging-ut, të shënuara qartë dhe pa përmasa. | |
| **Kërkesa për ndryshim planimetrie** (`DesignRequest`) | Kërkesë për ndryshim të brendshëm në një njësi, me komente dhe bashkëngjitje (FR-009, FR-029). Statuset: `OPEN` → `IN_REVIEW` → `APPROVED` / `REJECTED` → `DONE`. | Kërkesa e klientit e tipit `DESIGN_CHANGE`, që është hyrja nga portali. |
| **Rishikimi teknik** | Miratim inxhinierik (`technical:review`, roli Inxhinier). | Rishikimi i publikimit, që bën Menaxheri. |
| **Informacioni i zbatimit** | Leximi i rishikimeve të aprovuara nga Arkitekti i zbatimit (`construction:read`, FR-033). | |
| **Konvertuesi CAD** | Nuk ka. DWG/DXF ruhen të pandryshuara dhe kërkohet një SVG/PDF i përputhshëm (ADR 0004). | |

### 1.9 Dokumentet dhe shënimet

| Termi | Përkufizimi | Mos e ngatërro me |
|---|---|---|
| **Dokumenti** (`Document`) | Skedar privat i klientit ose i transaksionit (FR-024). Llojet: kontratë premtimi, kontratë finale, revokim, shtojcë, marrëveshje kleringu, dokument identiteti, provë pagese, certifikatë punimesh, certifikatë pronësie, tjetër. | Aseti arkitekturor. |
| **Statuset e dokumentit** | `QUARANTINE` (pret skanimin antivirus) → `AVAILABLE`. Të tjerat: `REJECTED` (i infektuar, nuk shkarkohet kurrë), `SUPERSEDED`, `ARCHIVED`. | |
| **Kush ngarkon çfarë** | Kontrata, shtojca, revokime, ID: Admin, Menaxher, Agjent. Prova pagese: Admin, Financa. Kleringu dhe certifikata punimesh: Admin, Financa, Menaxher. Certifikata pronësie: shitja + financa. | |
| **Ndarja me klientin** | Dokumentet janë private. Klienti sheh vetëm ato që i janë ndarë **shprehimisht** dhe që i përkasin atij. | |
| **Historiku i aksesit** | Kush e ka parë ose shkarkuar një dokument (`documents:manage`). | |
| **Dokumenti i projektit** | Dokument i lidhur me projektin (`project_id`), p.sh. leje ndërtimi ose specifikim. E ngarkojnë vetëm ata që kanë `projects:write`. Zëvendësimi krijon version të ri dhe i vjetri bëhet `SUPERSEDED`. | Aseti arkitekturor i ndërtesës. |
| **Shënimi** (`EntityNote`) | Shënim i lidhur me rezervim, shitje, kontratë, klient, klering ose kërkesë. Mund të jetë `INTERNAL` (i brendshëm) ose `CUSTOMER_VISIBLE` (i dukshëm për klientin) (FR-017). | Aktiviteti CRM. |

### 1.10 Integrimi me Alpha (kontabiliteti)

| Termi | Përkufizimi |
|---|---|
| **AlphaWeb** | Programi kontabël i Messaj Construction. API-ja e tij **nuk është verifikuar**, ndaj sot punon vetëm një adapter **mock**. Shkrimi real (`ALPHA_WRITE_ENABLED`) është i fikur. |
| **Mënyra Alpha** (`ALPHA_MODE`) | `disabled`, `mock` ose `live`. `live` refuzohet jashtë prodhimit, që staging-u të mos shkruajë kurrë në Alpha. |
| **Outbox** | Radha e veprimeve për Alpha (klient, faturë shitjeje, arkëtim). Shkruhet në të njëjtin transaksion me veprimin e biznesit, ndaj asgjë nuk humbet dhe asgjë nuk dërgohet për një veprim të anuluar. |
| **Statuset e outbox-it** | `NOT_SYNCED`, `PENDING`, `PROCESSING`, `SENT_UNCONFIRMED`, `CONFIRMED` (lexuar mbrapsht nga Alpha), `FAILED` (riprovohet), `REMOTE_STATUS_UNKNOWN` (timeout gjatë shkrimit, nuk riprovohet verbërisht), `VERIFIED_NOT_FOUND`, `NEEDS_REVIEW`, `DEAD` (kërkon njeri), `SKIPPED` (API nuk e mbështet). |
| **Fatura e shitjes** | Krijohet në outbox **një herë për shitje**, në nënshkrimin e parë, sado kontrata të ketë më pas. |
| **Rakordimi** | Krahasimi i bilancit të klientit në Messaj Construction me Alpha. Vetëm lexim, nuk shkruan kurrë. |
| **Referenca e jashtme** | Lidhja e ID-së lokale me kodin në Alpha. |
| **Shuma kontraktuale / e arkëtuar / e faturuar** | Tri shuma të ndryshme që raportet i mbajnë të ndara: vlera e shitjes, paratë e marra dhe faturat fiskale në Alpha. |

### 1.11 Përdoruesit, rolet dhe siguria

| Termi | Përkufizimi |
|---|---|
| **Roli** | Grup lejesh: `ADMIN`, `SALES_MANAGER` (Menaxher shitjesh), `SALES_AGENT` (Agjent), `FINANCE` (Financa), `ARCHITECT` (Arkitekt), `ENGINEER` (Inxhinier), `SITE_ARCHITECT` (Arkitekt zbatimi), `VIEWER` (Shikues), `CUSTOMER` (Klient, vetëm portal). |
| **Leja** (`Permission`) | Veprim i lejuar, p.sh. `sales:create`. Kontrollohet **gjithmonë në server**, dhe UI vetëm fsheh. Burimi i së vërtetës: `apps/api/app/core/rbac.py`. |
| **Grant projekti / njësie** | Kufizim sipas projektit ose njësisë për stafin e kufizuar (agjentë të jashtëm, inxhinierë). Leja e rolit dhe granti janë dy kontrolle të ndara, dhe të dyja duhen (ADR 0010). Admini është global. |
| **Stafi i kufizuar** | Llogari që sheh vetëm projektet ose njësitë e caktuara. Llogaria e re e kufizuar fillon pa asnjë grant. |
| **Fushat e ndjeshme** | Emri i klientit, çmimi i negociuar dhe vlera e marrëveshjes nuk u shfaqen Arkitektit, Inxhinierit dhe Shikuesit. |
| **MFA** | Verifikim me dy hapa (TOTP + kode rikuperimi) për stafin, i detyrueshëm për rolet në `MFA_REQUIRED_ROLES`. |
| **Auditi** | Regjistër vetëm-shtim i çdo veprimi kritik (kush, roli, kur, IP, para/pas, arsyeja). Databaza bllokon ndryshimin ose fshirjen e tij. |
| **Arsyeja e detyrueshme** | Zgjatja, lirimi, anulimi, revokimi dhe korrigjimet kërkojnë arsye, e cila ruhet në audit. |

### 1.12 Website-i publik, onboarding dhe raportet

| Termi | Përkufizimi |
|---|---|
| **Website-i publik** | Faqja e projekteve, kërkuesi i apartamenteve, faqja e njësisë dhe format e kontaktit/vizitës. Nuk tregon klientë, shitje ose statistika shitjesh. |
| **Statusi publik `INQUIRY`** | Njësitë e publikuara shfaqen pa status shitjeje ("pyet agjentin"), që konkurrentët të mos shohin inventarin real (FR-041). |
| **Shfaqja e çmimeve** | Çmimet shfaqen vetëm nëse `PUBLIC_SHOW_PRICES` është aktiv **dhe** projekti e lejon (FR-043). |
| **CMS i faqes kryesore** | Teksti, imazhi/video, kontakti dhe statistikat e faqes kryesore. Punohen në draft → parapamje → publikim (`public:manage`). |
| **Import Center** | Importi i inventarit nga Excel me **provë të thatë** (dry run, statusi `VALIDATED`), pastaj zbatim (`APPLIED`) ose anulim. Importi i përsëritur nuk dyfishon (ADR 0003). |
| **Hartëzimi masiv i aseteve** | Sugjerime lidhjeje skedar → kat/njësi sipas emrit. Rishikohen gjithmonë dhe ngarkohen si draft. |
| **Gatishmëria e projektit** (readiness) | Lista kontrolli e asaj që i mungon një projekti para publikimit ose shitjes. |
| **Shablloni i kontratës** | Model DOCX me vendmbajtës: `DRAFT` → `ACTIVE` (versioni në përdorim) → `RETIRED`. |
| **Qendra e raporteve** | Raporte me filtra, eksport (CSV/XLSX/PDF) dhe printim (FR-020), të kufizuara sipas lejeve dhe granteve. |
| **Dashboard-i ekzekutiv** | Statistika mujore dhe kumulative për projekt dhe total (FR-050). Muajt janë në UTC. |

---

## Pjesa 2 — Proceset e biznesit

### P1. Ngritja e projektit dhe e inventarit

1. **Krijimi i strukturës:** projekti → ndërtesat → hyrjet → katet → njësitë, me import Excel ose **manualisht hap pas hapi** (ose me seed për demo).
2. **Importi:** ngarko skedarin → **provë e thatë** (raport gabimesh/ndryshimesh, asgjë nuk shkruhet) → **zbato** ose **anulo**.
2b. **Krijimi manual:** **Projektet → Projekt i ri** (krijohet si draft, i papublikuar) → **Struktura**: shto ndërtesën → hyrjet dhe katet → njësitë në çdo kat. Çdo formë validohet njësoj si importi; gabimet shfaqen me mesazh dhe asgjë nuk ruhet. Ndryshimet bëhen nga i njëjti ekran; njësitë e kyçura nuk ndryshohen; heqja bëhet me **arkivim**. Çdo veprim ruhet në **historik**.
3. **Asetet:** Arkitekti ngarkon fasadën, planimetritë dhe galerinë → vizaton poligonet → **dërgon për rishikim** → Menaxheri **miraton/refuzon** → publikohet.
4. **Gatishmëria:** kontrollo çfarë mungon (çmime, plane, poligone) → **publiko projektin** në website (cilësimet publike, çmimet, harta, SEO).

### P2. Nga interesi te kërkesa (website dhe portal)

```
Vizitor ── forma publike ──▶ Kërkesë CONTACT/INFORMATION/VISIT (mund të jetë anonime)
Klient i regjistruar ── portal ──▶ Kërkesë RESERVATION / DESIGN_CHANGE / FINANCIAL / ...
        │
        ▼
NEW ──(rutim automatik ose caktim)──▶ ASSIGNED ──▶ IN_PROGRESS ──▶ PENDING_APPROVAL
                                                                 ├─▶ APPROVED ──▶ CLOSED
                                                                 └─▶ REJECTED ──▶ CLOSED
(klienti mund ta tërheqë: CANCELLED)
```

- Regjistrimi publik krijon **vetëm** llogari `CUSTOMER` dhe kërkon verifikim email-i.
- Kërkesa **nuk e prek inventarin**. Vetëm miratimi i një kërkese `RESERVATION` krijon rezervimin (P3).
- Për çdo klient dhe njësi lejohet vetëm një kërkesë aktive për rezervim.

### P3. Rezervimi

```
            rezervo (kyçje e njësisë)
AVAILABLE ───────────────────────────▶ RESERVED      Rezervimi: ACTIVE
    ▲                                     │
    ├────── lirim me arsye ───────────────┤          → RELEASED
    ├────── skadim automatik ─────────────┤          → EXPIRED
    │                                     │ shitje te i njëjti klient
    │                                     ▼
    │                                 CONTRACTED      → CONVERTED
```

1. Agjenti zgjedh njësinë **AVAILABLE** dhe klientin, dhe vendos kushtet: çmimin/m², mënyrën e shlyerjes dhe planin e kësteve.
2. Serveri kyç njësinë, rikontrollon statusin, llogarit vlerën dhe zbritjen dhe e validon planin.
3. Nëse zbritja > 5%, `approval_status = PENDING` → Menaxheri miraton ose refuzon.
4. Afati: 7 ditë si parazgjedhje. Paralajmërim 2 ditë para. Zgjatje me arsye, maksimumi 90 ditë gjithsej.
5. Mbyllja: **konvertim në shitje**, **lirim me dorë**, ose **skadim automatik** (çdo 15 min ose me ekzekutimin e njoftimeve).

### P4. Shitja dhe cikli i kontratës

```
Rezervim ACTIVE (miratuar) ──konvertim──▶ Shitje DRAFT
AVAILABLE ───────────shitje direkte─────▶ Shitje DRAFT
                                            │ gjenero PROMISE (ose FINAL direkt)  [ISSUED]
                                            │ nënshkruaj (Menaxheri)              [SIGNED]
                                            ▼
                                       Shitje CONTRACTED   Njësia CONTRACTED
                                       + fatura në outbox për Alpha (një herë)
           ┌────────────────────────────────┼─────────────────────────────────┐
  gjenero FINAL nga premtimi        AMENDMENT (shtojcë)            REVOCATION (kërkesë)
  nënshkruaj → PROMISE FINALIZED    vetëm regjistrim                 PENDING_APPROVAL
                                                                       │ miratim nga person i dytë
                                    pagesa të plota                    ▼
                                    ──▶ Shitje COMPLETED        Shitje REVOKED, këstet CANCELLED,
                                        Njësia SOLD             arkëtimet mbeten; njësia mbetet e zënë
                                                                       │ lirim i veçantë (+ rimbursime)
                                                                       ▼
                                                                Njësia AVAILABLE
```

- **Anulimi i shitjes** (`sales:cancel`, me arsye) lejohet vetëm **para** se të ketë kontratë të nënshkruar.
- Kontrata e pafirmuar mund të rigjenerohet. Versioni i vjetër bëhet `SUPERSEDED`.
- Pas nënshkrimit plotësohen Nr. Rep./Kol. dhe të dhënat noteriale.
- Kontrata DOCX gjenerohet nga shablloni aktiv, sipas gjuhës së klientit.

### P5. Arkëtimet (pagesat) dhe njoftimet

1. Plani i kësteve krijohet me shitjen, ose transferohet nga rezervimi.
2. **Financa regjistron arkëtimin** (`CASH`/`BANK`, data, referenca bankare, çelësi i idempotencës). Kontrollohet kufiri cash, dhe shuma totale nuk mund të kalojë vlerën.
3. Sistemi rillogarit këstet me FIFO (`PENDING`/`PARTIAL`/`PAID`). Kur paguhet gjithçka, shitja bëhet `COMPLETED`.
4. **Gabim?** Bëhet anulim (`REVERSAL`) me arsye, dhe pastaj arkëtim i ri. Asgjë nuk fshihet.
5. Arkëtimi shtohet në outbox për Alpha.
6. **Njoftimet:** puna ditore krijon njoftime për këste që skadojnë sot, këste në vonesë, rezervime që skadojnë dhe përmbledhjen mujore. Me ekzekutim të përsëritur nuk dyfishohen.
7. Këstet me **klering** konfirmohen si të kompensuara dhe nuk krijojnë arkëtim.

### P6. Kleringu

```
DRAFT (njësitë bllokohen si CLEARING) ─submit─▶ PENDING_APPROVAL ─miratim─▶ ACTIVE
   │                                                 └─refuzim─▶ (kthehet)
   └─ anulim (vetëm pa shlyerje) ─▶ CANCELLED, njësitë kthehen AVAILABLE
ACTIVE ─shlyerje kompensimi/diference─▶ PARTIALLY_SETTLED ─▶ FULLY_SETTLED
```

- Shlyerjet regjistrohen nga Financa (`clearing:settle`) dhe korrigjohen me `REVERSAL`.
- Kontrata e kleringut gjenerohet dhe nënshkruhet pa efekt kontabël në shitje.

### P7. Ndryshimet arkitekturore (planimetri)

1. Kërkesa vjen nga klienti (portal, `DESIGN_CHANGE`) ose nga stafi (`design:create`).
2. Kërkesa për ndryshim lidhet me njësinë dhe me informacionin tregtar: klientin, çmimin dhe pagesat (FR-034).
3. `OPEN` → `IN_REVIEW` (Arkitekti shqyrton dhe komenton; Inxhinieri jep rishikim teknik) → `APPROVED` / `REJECTED` → `DONE`.
4. Planimetria e re ngarkohet si version i ri i asetit dhe kalon nga rrjedha e publikimit. Historiku i versioneve ruhet (FR-031).
5. Arkitekti i zbatimit lexon rishikimet e aprovuara.

### P8. Dokumentet

Ngarkimi (sipas rolit dhe llojit) → `QUARANTINE` → skanim antivirus → `AVAILABLE` ose `REJECTED` → (opsionale) **ndaje me klientin** → klienti e shkarkon nga portali → arkivim ose zëvendësim me version të ri. Çdo shkarkim regjistrohet.

### P9. Portali i klientit

Klienti hyn me llogarinë e vet dhe sheh **vetëm të dhënat e veta**: pronat, kontratat, këstet dhe pagesat, dokumentet e ndara, kërkesat, të preferuarat dhe njoftimet. Mund të dërgojë dhe tërheqë kërkesa.

### P10. Raportimi dhe dashboard-et

Çdo rol sheh hapësirën e vet të punës (`/reports/workspace`). Raportet respektojnë lejet dhe grantet e projektit. Eksporti (CSV/XLSX/PDF) përdor të njëjtin filtër si parapamja.

### P11. Sinkronizimi me Alpha

Veprim biznesi → rresht në outbox (i njëjti transaksion) → dërgim periodik (`SKIP LOCKED`, riprovim me pritje në rritje deri në 8 herë) → konfirmim me lexim → `CONFIRMED`. Rastet e paqarta shkojnë te `NEEDS_REVIEW` ose `DEAD` dhe trajtohen nga njeriu (riprovim manual). Rakordimi i bilanceve bëhet vetëm me lexim.

### P12. Administrimi dhe kontrolli

Admini krijon përdoruesit, cakton rolin dhe grantet (projekte ose njësi), menaxhon MFA-në, sheh auditin dhe outbox-in dhe vendos cilësimet. Çdo korrigjim ndjek parimin "anulo dhe regjistro sërish", jo "fshi".

---

## Pjesa 3 — Funksionalitetet sipas proceseve

Kolona **Roli** tregon rolet që e kanë lejen (Admin i ka të gjitha). Shkurtimet: **M** = Menaxher shitjesh, **A** = Agjent, **F** = Financa, **Ark** = Arkitekt, **Inx** = Inxhinier, **AZ** = Arkitekt zbatimi, **Sh** = Shikues, **K** = Klient. Kolona **API** tregon prefiksin në `/api/v1`.

### 3.1 Katalogu dhe inventari (P1)

| Funksionaliteti | Roli | API / Kodi | Kërkesa |
|---|---|---|---|
| Lista dhe detajet e projekteve, ndërtesave dhe inventarit | të gjithë stafi | `catalog`: `/projects`, `/projects/{id}/buildings`, `/projects/{id}/inventory` | FR-001, FR-003 |
| Lista e njësive me filtra dhe paneli i detajeve (fushat e ndjeshme sipas rolit) | të gjithë stafi | `/units`, `/units/{id}` | FR-003, FR-019 |
| Planimetria interaktive e katit, me statuse | të gjithë stafi | `/floors/{id}/plan-details`, `design/architecture/{project}/explorer` | FR-019 |
| Ndryshimi i çmimit të listës | M | `PATCH /units/{id}/price` | FR-013 |
| Bllokimi dhe zhbllokimi i njësisë | M | `/units/{id}/block`, `/unblock` | |
| Statistikat e inventarit (numër dhe m², të shitura/pashitura) | sipas lejes | `reporting/inventory-stats` | FR-003, FR-012 |
| Import inventari: shablloni, provë e thatë, raport CSV, zbatim/anulim, historik | M (import); të gjithë stafi (lexim) | `onboarding/imports/*` | FR-040 |
| Krijimi dhe ndryshimi manual i projektit, ndërtesave, hyrjeve dhe kateve (draft, i njëjti validim si importi) | M (`projects:write`) | `POST /projects`, `PATCH /projects/{id}`, `/projects/{id}/buildings`, `/buildings/{id}/entrances`, `/buildings/{id}/floors`, `PATCH /buildings/{id}`, `PATCH /floors/{id}` | FR-040 |
| Krijimi dhe ndryshimi manual i njësive (vetëm `AVAILABLE`/`BLOCKED`, njësitë e kyçura nuk ndryshohen) | M (`units:write`) | `POST /floors/{id}/units`, `PATCH /units/{id}` | FR-040 |
| Arkivimi dhe rikthimi (pa fshirje) | M | `POST /{buildings,entrances,floors,units}/{id}/archive`, `/restore` | |
| Struktura e plotë dhe historiku i ndryshimeve të projektit | M | `/projects/{id}/structure`, `/projects/{id}/history` | |
| Dokumentet e projektit (leje, specifikime) me versione | M (`projects:write` + `documents:upload`) | `POST /documents` me `project_id` | FR-024 |
| Gatishmëria e projektit dhe eksporti i saj | të gjithë stafi | `onboarding/projects/{id}/readiness` | |
| Kartela e pronës (status, kat, plan, rezervime, shitje, pagesa, dokumente, ndryshime) | sipas lejeve | UI e inventarit | FR-030, FR-034 |

### 3.2 CRM dhe klientët

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Lista, krijimi dhe ndryshimi i klientëve (kontrolli i dyfishimit) | M, A (shkrim); F (lexim) | `customers`: `GET/POST ""`, `PATCH /{id}` | FR-008 |
| Kartela dhe pasqyra e klientit, e konsoliduar ose sipas projektit | M, A, F | `/customers/{id}/statement` | FR-021 |
| Historiku i aktiviteteve dhe shënimet | M, A, F | `customers/{id}`, `notes` | FR-017 |
| Situata e klientit në Alpha (bilanci, rakordimi) | F, Admin | `integrations/alpha` | FR-022, FR-046 |

### 3.3 Kërkesat e klientit (P2)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Format publike: kontakt, informacion, vizitë (me kufizim kërkesash për IP) | vizitor | `public/*`, `portal/requests` | FR-043 |
| Regjistrimi, verifikimi i email-it, rivendosja e fjalëkalimit | vizitor | `auth/register`, `/verify-email`, `/password/*` | |
| Dërgimi, lista dhe tërheqja e kërkesave nga portali | K | `portal/requests` | |
| Radha e kërkesave: e gjitha (M), e caktuar + e përbashkët (A, F, Ark) | sipas lejes | `requests`: `GET ""`, `/{id}` | |
| Caktimi, marrja nga radha, ndryshimi i statusit | M (caktim); A, F, Ark (trajtim) | `/{id}/assign`, `/claim`, `/status` | |
| Miratimi i kërkesës për rezervim → krijon rezervimin | M | `/{id}/approve` | FR-011 |
| Konfigurimi i rutimit sipas projektit/llojit | M, Admin | `requests/routing` | |

### 3.4 Rezervimet (P3)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Krijimi i rezervimit me kushte të negociuara dhe plan kësteve | M, A | `POST /reservations`, `inventory/service.reserve_unit` | FR-010, FR-011, FR-014, FR-015 |
| Llogaritja e çmimit/zbritjes dhe validimi i planit | M, A | `terms.compute_terms`, `validate_schedule`, `sales/preview-plan` | FR-014, FR-015 |
| Rinegocimi i kushteve (rinis miratimin) | M, A | `PUT /reservations/{id}/terms` | |
| Miratimi ose refuzimi i zbritjes mbi pragun | M | `/reservations/{id}/discount-decision` | FR-014 |
| Zgjatja (≤ 90 ditë) dhe lirimi, me arsye | M | `/reservations/{id}/extend`, `/release` | FR-044 |
| Skadimi automatik dhe paralajmërimi para skadimit | sistemi | `expire_due_reservations`, `run_reminders` | FR-011, FR-044 |
| Konvertimi në shitje | M, A | `/reservations/{id}/convert` | FR-014 |
| Mbrojtja nga shitja e dyfishtë (kyçje + indeks unik + test konkurrence) | sistemi | `inventory/service.py`, `tests/test_reservations.py` | FR-010 |

### 3.5 Shitjet dhe kontratat (P4)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Krijimi i shitjes (direkte ose nga rezervimi) | M, A | `POST /sales` | FR-004 |
| Parapamja e planit të kësteve | M, A | `/sales/preview-plan` | FR-015 |
| Anulimi i shitjes para nënshkrimit, me arsye | M | `/sales/{id}/cancel` | FR-013 |
| Gjenerimi i kontratës (premtim/finale), versionet, anulimi i kontratës së pafirmuar | M, F | `/sales/{id}/contracts` | FR-005, FR-023 |
| Nënshkrimi → shitja `CONTRACTED`, fatura në outbox | M (`sales:approve`) | `/contracts/{id}/sign` | FR-005 |
| Kontrata finale nga premtimi i nënshkruar | M, F | `/contracts/{id}/final` | FR-023, FR-048 |
| Shtojcat | M, F | `/contracts/{id}/amendments` | FR-037 |
| Regjistri noterial: Nr. Rep./Kol. | M, F | `PATCH /contracts/{id}/register` | FR-016 |
| Revokimi: kërkesë (M, F) → rishikim financiar → miratim nga person i dytë (M) | M, F / M | `/contracts/{id}/revocation`, `/revocation-decision`, `/sales/{id}/revocation-review` | FR-013, FR-023 |
| Lirimi i njësisë pas revokimit | M | `/sales/{id}/release-unit` | FR-023 |
| Shabllonet DOCX: ngarkim, aktivizim, parapamje, gjenerim DOCX | Admin (shabllone); M (gjenerim) | `onboarding/contract-templates/*`, `/contracts/{id}/docx` | FR-005 |
| Regjistri i kontratave | M, A, F | Qendra e raporteve `contracts_register` | FR-016 |

### 3.6 Arkëtimet dhe njoftimet (P5)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Lista e kësteve me bilanc (FIFO) | M, F | `collections/installments` | FR-004, FR-018 |
| Regjistrimi i arkëtimit cash/bankë (idempotent, kufiri cash) | F | `POST collections/receipts` | FR-004, FR-015 |
| Anulimi i arkëtimit (`REVERSAL`) | F | `/receipts/{id}/reverse` | FR-013 |
| Konfirmimi i kësteve me klering | F | `/installments/{id}/clearing-settle` | FR-015, FR-025 |
| Njoftimet: ekzekutimi, lista, shënimi si të lexuara | sistemi / përdoruesi | `collections/notifications*` | FR-006 |
| Dërgimi me email (radhë e enkriptuar, `MAIL_MODE`) | sistemi | `core/mail.py` | FR-053 (pjesërisht) |

### 3.7 Kleringu (P6)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Krijimi i marrëveshjes me njësi dhe zëra | M | `POST clearing` | FR-025, FR-035 |
| Dërgimi për miratim, miratimi/refuzimi | M | `/{id}/submit`, `/{id}/decision` | FR-025 |
| Anulimi i kontrolluar (pa shlyerje) | M | `/{id}/cancel` | FR-013 |
| Shlyerje kompensimi ose diference, dhe anulimi i tyre | F | `/{id}/settlements`, `/settlements/{id}/reverse` | FR-025 |
| Kontrata e kleringut | M | `/{id}/contracts` | FR-025 |
| Raporti i kleringjeve | M, F, Sh | Qendra e raporteve `clearing` | FR-035 |

### 3.8 Arkitektura dhe ndryshimet (P1, P7)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Studio: paneli i arkitektit, asetet, versionet, historiku | Ark, M, Inx, AZ (shikim) | `design/architecture/*`, `/assets`, `/summary` | FR-026, FR-031 |
| Ngarkimi i renderave, videove, planeve, CAD | Ark, M | `POST design/architecture` | FR-002, FR-026 |
| Vizatimi i poligoneve dhe lidhja me kat/njësi, trashëgimi gjeometrie | Ark | `PUT /architecture/{id}`, `/inherit-geometry` | FR-019 |
| Dërgimi për rishikim → miratim/refuzim → publikim, renditja e galerisë | Ark (dërgim); M (publikim) | `/submit`, `/approve`, `/reject`, `/position` | |
| Kopertina e projektit: foto e parë e publikuar e galerisë, e njëjtë në ERP dhe website; **Vendos si kopertinë** | M (ndryshim); të gjithë stafi (lexim) | `/architecture/{id}/cover`, `/projects/covers`, `/projects/{id}/gallery` | FR-001 |
| Arkivimi i aseteve | Ark, M | `/archive` | |
| Shkarkimi i planit PDF (i brendshëm dhe publik) | stafi / publiku | `/architecture/{id}/pdf`, `/public/architecture/{id}/pdf` | FR-019 |
| Hartëzimi masiv i skedarëve (sugjerim + manifest) | M | `onboarding/projects/{id}/assets/*` | FR-040 |
| Kërkesat për ndryshim planimetrie: krijim, komente, status | M, A (krijim); Ark (shqyrtim); Inx (teknik) | `design`: `GET/POST ""`, `/{id}/comments`, `/{id}/status` | FR-009, FR-029 |
| Leximi i informacionit për zbatim | AZ | `construction:read` | FR-033 |

### 3.9 Dokumentet (P8)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Ngarkimi sipas llojit dhe rolit, skanimi antivirus | M, A, F | `POST documents`, `documents/scanner.py` | FR-024, FR-049 |
| Lista dhe shkarkimi | M, A, F | `GET documents`, `/{id}/content` | FR-024 |
| Ndarja me klientin | M (`documents:manage`) | `/{id}/share` | |
| Arkivimi dhe historiku i aksesit | M | `/{id}/archive`, `/{id}/access` | |
| Shkarkimi nga portali (vetëm dokumentet e ndara) | K | `portal/documents/{id}/download` | |

### 3.10 Portali i klientit (P9)

| Funksionaliteti | Roli | API |
|---|---|---|
| Pasqyra: pronat, kontratat, këstet, pagesat | K | `portal/overview` |
| Kërkesat: dërgim, listë, tërheqje | K | `portal/requests` |
| Të preferuarat | K | `portal/favorites` |
| Njoftimet | K | `portal/notifications` |

### 3.11 Website-i publik

| Funksionaliteti | API | Kërkesa |
|---|---|---|
| Faqja kryesore nga CMS | `public/website` | |
| Projektet, faqja e projektit, harta, galeria, video në ekran të plotë | `public/projects`, `/projects/{key}` | FR-001, FR-002, FR-027, FR-028 |
| Kërkuesi i njësive dhe faqja e njësisë (status neutral, çmime sipas cilësimit) | `public/units`, `/finder-options`, `/units/{id}` | FR-041, FR-043 |
| Statistikat publike (vetëm nga inventari i publikuar, pa të dhëna financiare) | `public/stats` | FR-041 |
| Eksploruesi publik fasadë → kat → njësi | `design/public/projects/{key}/architecture` | FR-019 |
| Menaxhimi i CMS dhe i publikimit të projekteve | `admin/website/draft`, `catalog/projects/{id}/public` (M, Admin) | FR-043 |

### 3.12 Raportimi (P10)

| Raporti | Leja | Kërkesa |
|---|---|---|
| Hapësira e punës sipas rolit | sipas rolit | |
| Dashboard-i financiar/ekzekutiv (KPI, 12 muaj arkëtime, për projekt) | `finance:dashboard` (M, F, Sh) | FR-007, FR-050 |
| Parashikimi i arkëtimeve sipas muajve (bankë/cash/total) | `payments:read` | FR-047 |
| Qendra e raporteve: performanca e projektit, inventari, shitjet, arkëtimet e pritshme, arkëtimet aktuale, pasqyra e klientit, regjistri i kontratave, rezervimet, vonesat, kleringjet; eksport CSV/XLSX/PDF | sipas raportit | FR-012, FR-018, FR-020 |
| Eksportet e vjetra CSV (njësi, shitje, këste, klientë) | `reports:read` | FR-012 |

### 3.13 Alpha (P11)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Outbox: lista, përmbledhja, riprovimi manual | F, Admin | `admin/integrations/outbox*` | FR-022 |
| Dërgimi periodik, konfirmimi, verifikimi i rasteve të paqarta | sistemi | `integrations/alpha/outbox.py` | FR-022 |
| Rakordimi i bilanceve (vetëm lexim) | F | `integrations/alpha/service.run_reconciliation` | FR-046 |
| Lidhja klient ↔ kodi në Alpha | F | `set_mapping` | FR-022 |

### 3.14 Administrimi dhe siguria (P12)

| Funksionaliteti | Roli | API | Kërkesa |
|---|---|---|---|
| Hyrja, profili dhe lejet efektive | të gjithë | `auth/login`, `/me` | |
| Përdoruesit: krijim, ndryshim roli, çaktivizim | Admin | `admin/users` | |
| Grantet e projekteve/njësive | Admin | `admin/users/{id}/projects` | FR-042 |
| MFA: regjistrim, konfirmim, rivendosje | përdoruesi / Admin | `auth/enroll`, `/confirm`, `/{id}/reset` | |
| Regjistri i auditit | Admin | `audit-events` | FR-013 |
| Kufizimi i hyrjeve dhe formave për IP | sistemi | `core/ratelimit.py` | |
| Backup dhe rikuperim (të provuara manualisht) | ops | `docs/architecture/consistent-backup.md` | FR-039 |

---

## Pjesa 4 — Rregullat që nuk thyhen kurrë

1. **Asnjë shitje e dyfishtë:** kyçje `FOR UPDATE` mbi njësinë, rikontroll i statusit në server, dhe indeks unik i pjesshëm (një rezervim aktiv dhe një shitje e hapur për njësi).
2. **Asnjë fshirje financiare:** arkëtimet, shitjet dhe kontratat nuk fshihen. Korrigjohen me `REVERSAL`, `CANCELLED`, `VOID` ose `REVOKED`.
3. **Auditi është vetëm-shtim:** databaza bllokon ndryshimin ose fshirjen e tij.
4. **Vlera e shitjes numërohet një herë:** kontratat finale dhe shtojcat nuk e dyfishojnë të ardhurën.
5. **Kompensimi nuk është arkëtim:** kleringu nuk hyn në cash/bankë.
6. **Kërkesa nuk ndryshon inventarin:** vetëm miratimi krijon rezervim.
7. **Revokimi kërkon dy persona**, dhe lirimi i njësisë është hap i veçantë.
8. **Lejet kontrollohen në server**, dhe grantet e projektit janë kontroll shtesë.
9. **Website-i nuk zbulon** shitje, klientë, statuse reale ose statistika shitjesh.
10. **Staging-u nuk shkruan kurrë në Alpha prodhim**, dhe shkrimi real në Alpha është i fikur.

## Pjesa 5 — Çfarë mungon ose është e pjesshme (dhjetor 2026)

Burimi: `docs/implementation-status.md` dhe `docs/requirements/`.

- **Alpha:** vetëm mock. Fatura fiskale nga website-i (FR-051) dhe situata reale nga Alpha (FR-046) varen nga verifikimi i API-së.
- **Rishitja e kleringut / kalimi i të drejtave (FR-036)**, **palë dhe kontrata të shumëfishta për njësi (FR-037)**, **arkëtime për palë të treta (FR-038)** dhe **bashkimi/ndarja e njësive (FR-052)**: modeli aktual mbështet një shitje për njësi. Shpërndarjet shumë-njësi/shumë-shitje janë vetëm të projektuara (ADR 0012).
- **Tipologjia origjinale / e modifikuar / zyrtare (FR-032)** dhe **regjistri i plotë i ndryshimeve për zbatim (FR-033)**: pjesërisht.
- **Njoftimet:** in-app dhe email. WhatsApp/SMS janë të pakonfirmuara (FR-053).
- **Integrimi me website-in zyrtar (FR-041/042/045):** kërkon akses te faqja reale.
- **Konvertuesi CAD:** nuk ka.
