# ATTACK_REVIEW.md — Seksioni K: Attack-class review

Vazhdim i `AUDIT.md`. Data: 2026-12-11. Modaliteti: vetëm-lexim mbi kodin e aplikacionit (asnjë skedar aplikacioni nuk u ndryshua).

**Çfarë u shtua në repo:** vetëm skedarë të rinj. `apps/api/tests/security/test_attack_review.py` (+ `__init__.py`) dhe ky dokument. Përveç tyre, nga auditi i mëparshëm: `AUDIT.md`, `scripts/audit/route_matrix.py`.

**Çfarë u ekzekutua:**
- `pytest apps/api/tests/security` kundër bazës lokale `messaj_test` (në kontejnerin Postgres lokal, porti 5433), me `APP_ENV=test`, `STORAGE_BACKEND=memory`. Baza e zhvillimit `messaj` nuk preket, pasi suita rivendos skemën vetëm në `messaj_test`. Nuk u prek S3, AlphaWeb apo shërbim tjetër i jashtëm.
- Disa kërkesa lexim-vetëm (`HEAD`/`GET`) të dërgura te stack-u lokal në ekzekutim (`localhost:3002` dhe `localhost:8002`) për të konfirmuar header-at dhe `/docs`.

**Rezultati i suitës:** `10 passed, 4 xfailed`. Testet `xfail(strict=True)` pohojnë sjelljen e sigurt që kodi aktual **nuk** e jep. Kalojnë si xfail sa kohë problemi ekziston dhe bëhen të kuqe (XPASS) pasi të rregullohet; atëherë hiqet shënimi. Me `--runxfail` secili dështon për arsyen e pritur (dokumentuar më poshtë). Një test CSV dështoi fillimisht nga gabimi im (kod njësie >32 karaktere); u korrigjua dhe u ri-ekzekutua.

**Legjenda:** PASS / PARTIAL / FAIL / N/A. "Needs verification" = e pasigurt nga kodi vetëm.

---

## 0. Gjetje urgjente që duhen parë menjëherë

1. **Tuneli publik është aktiv tani.** `docker ps` tregon `messaj-devtunnel-tunnel-1` të nisur (17 orë) mbi stack-un që ka përdoruesit demo me fjalëkalim të njohur (shih F-01 në `AUDIT.md`). Nuk e kontaktova URL-në publike. Nëse stack-u nuk duhet të jetë i arritshëm nga interneti, ndale me `infra/dev-tunnel/stop.ps1`. Nëse ka të dhëna që nuk janë fiktive, ndërroi fjalëkalimet e demo-s.
2. Konfirmuar live (GET lokal): `/docs` dhe `/api/v1/openapi.json` kthejnë 200 pa autentikim; faqja `/sq/login` e web-it nuk kthen asnjë nga `X-Frame-Options`, `Content-Security-Policy`, `Strict-Transport-Security`, `Referrer-Policy`. Kjo konfirmon F-05 dhe F-06.

---

## 1. Tabela përmbledhëse

| # | Klasa | Statusi | Gjetje |
|---|---|---|---|
| 1 | SQL injection | **PASS** (+ K-05 Low) | Asnjë SQL i ndërtuar nga input. `LIKE` pa escape për `%`/`_` |
| 2 | XSS | **PASS** | Një sink (`dangerouslySetInnerHTML`) me përmbajtje konstante; SVG me allowlist |
| 3 | CSRF / clickjacking | **PARTIAL** | CSRF mbrohet nga `SameSite=lax`; clickjacking **FAIL** (pa header-a) |
| 4 | SSRF | **PASS** | Asnjë fetch server-side drejt URL-së së dhënë nga përdoruesi |
| 5 | Parsera XML/ZIP/imazhe | **PASS** (+ K-09 needs verification) | `defusedxml`, kufij arkivi, `Image` me kufi pikselësh |
| 6 | Path traversal / skedarë | **PASS** | Çelësat S3 vijnë nga UUID, jo nga emri i skedarit |
| 7 | Command injection / SSTI | **PASS** | Asnjë `subprocess/eval/pickle/yaml`; DOCX me `escape()` |
| 8 | Autorizim (BOLA/BFLA) | **PARTIAL** | Kontroll i fortë në çdo ID; një mungesë: **K-02** (konfirmuar me test) |
| 9 | JWT / sesione | **PASS** (+ K-10 Low) | `alg=none` dhe claim të ndryshuar refuzohen; logout vret tokenin |
| 10 | Logjikë biznesi / race | **PARTIAL** | Double-sale/pagesa të dyfishta mbrohen (provuar); **K-01** deadlock (konfirmuar) |
| 11 | Injektim në eksporte | **FAIL** | **K-03** CSV formula injection (konfirmuar). CRLF në email: PASS |
| 12 | Open redirect / host poisoning | **PASS** | `safeNext()`; linku i reset-it vjen nga `MAIL_PUBLIC_URL` |
| 13 | DoS | **PARTIAL** | Pa pagination në 4 lista kryesore (**K-07**); rate-limit i dobët (F-03); 500 për fjalëkalim të gjatë (**K-04**) |
| 14 | Zbulim informacioni | **FAIL** | `/docs`, `openapi.json`, `/health` me `env` (konfirmuar live) |
| 15 | Zinxhiri i furnizimit | **PARTIAL** | Pa install scripts; imazhe pa digest; skanim i varësive pastër; CI pa container scan |
| 16 | Privatësia / PII | **PARTIAL** | **K-06** PII e pandryshueshme në `audit_events`; eksportet respektojnë lejet |

---

## 2. Gjetjet e reja (K-xx)

### K-01 — Deadlock ABBA midis `release_reservation` dhe `create_sale` · Medium · **konfirmuar me test**
- **Rruga e sulmit/rastit:** një menaxher çliron (ose job-i skadon) një rezervim në të njëjtën kohë që mbajtësi i rezervimit e konverton në shitje.
- **Sink:** `modules/inventory/service.py:277-289` kyç `reservation` **pastaj** `unit` (`_lock_active`/`with_for_update`, pastaj `_lock_unit`). `modules/sales/service.py:212-224` kyç `unit` **pastaj** `reservation`. Radhë e anasjelltë e kyçeve.
- **Provë:** `tests/security/test_attack_review.py::test_release_vs_sale_does_not_deadlock`. Një `sleep` i monkeypatch-uar te `_lock_unit` e zgjeron dritaren; rezultati: `psycopg.errors.DeadlockDetected` në njërën nga transaksionet.
- **Ndikim:** integriteti ruhet (PostgreSQL e anulon njërën transaksion, nuk ka double-sale), por përdoruesi merr HTTP 500 dhe `expire_due_reservations` mund të ndalet në mes (secili release bën `commit` veç e veç, pra vazhdon në thirrjen tjetër). Në ngarkesë reale probabiliteti është i ulët.
- **Zgjidhje:** radhë e vetme: kyç gjithmonë `unit` i pari. Në `release_reservation`/`_lock_active`/`extend`/`update_terms`/`decide_discount`, lexo `unit_id` pa kyç, kyç njësinë, pastaj rezervimin. Shto retry për `DeadlockDetected` (një herë) në shtresën e shërbimit.
- **Përpjekje:** 2–3 orë.

### K-02 — `require_customer()` është no-op për Sales Agent (BOLA mbi klientin) · Medium (shfrytëzueshmëri e ulët) · **konfirmuar me test**
- **Rruga e sulmit:** Sales Agent B njeh UUID-në e një klienti të Agent A dhe thërret `POST /reservations` ose `POST /sales` me të.
- **Sink:** `modules/access.py:106-108` kontrollon vetëm `is_project_restricted(user)`; Sales Agent nuk është i kufizuar sipas projektit, pra kontrolli kapërcehet. `customers_access()` e kufizon agjentin tek klientët e vet (`Customer.owner_id`, kërkesa, rezervime, shitje), por `reserve_unit` bën vetëm `db.get(Customer, id)` (`inventory/service.py:119`, pa kontroll pronësie).
- **Provë:** `test_agent_cannot_reserve_for_another_agents_customer` pret 403/404; kodi kthen **201**.
- **Ndikim:** pas krijimit të rezervimit, `customers_access()` i jep agjentit B dukshmëri mbi klientin (përmes `reservations_access`), pra kapërcehet kufizimi "agjenti sheh vetëm klientët e vet". Kërkon njohjen e UUID-së (jo e numërueshme), prandaj Medium e jo High. **Needs verification:** nëse UUID e klientit del në ndonjë rrugë të dukshme për agjentin tjetër (p.sh. kërkesa e përbashkët `REQUESTS_SHARED_QUEUE=true`).
- **Zgjidhje:** `require_customer` të aplikojë `customers_access(user)` edhe për `SALES_AGENT`, jo vetëm për përdorues të kufizuar. Mbaje rregullin "agjenti krijon klient të ri dhe bëhet pronar".
- **Përpjekje:** 2 orë + rishikim i rrjedhave që krijojnë klient dhe rezervojnë menjëherë.

### K-03 — CSV formula injection · Medium · **konfirmuar me test** (= F-08)
- **Sink:** `modules/reporting/router.py:523-540` (`csv.writer`), `modules/reporting/center.py:947-955`, `modules/onboarding/router.py:214, 383`. Asnjë prefiksim i `= + - @`.
- **Provë:** `test_csv_export_neutralises_formulas`: njësi me kod `=1+1` del në CSV si qelizë që fillon me `=`.
- **Burime të kontrolluara nga përdoruesi:** kodet e njësive (import XLSX), emra klientësh, `bank_reference`, mesazhe nga formulari publik (`POST /public/inquiries`, anonim). **Needs verification:** cilat prej tyre hyjnë në eksportet e disponueshme (emrat e klientëve hyjnë në `installments`).
- **Ndikim:** Finance/Admin hap CSV në Excel; formula mund të nxjerrë të dhëna ose të hapë lidhje. Sulmuesi mund të jetë anonim.
- **Zgjidhje:** funksion `csv_safe()` që prefikson `'` kur qeliza fillon me `= + - @ \t \r`, i përdorur në të gjitha `csv.writer` dhe në XLSX. Pasi të rregullohet, hiq `xfail` nga testi.
- **Përpjekje:** 2 orë.

### K-04 — Fjalëkalim >72 bajt → HTTP 500 · Low · **konfirmuar me test** (= F-09)
- **Sink:** `core/security.py:27`; limitet e skemës janë 128 karaktere. Test: `test_long_password_is_not_a_server_error` merr 500.
- **Zgjidhje:** pre-hash (SHA-256 → base64) para bcrypt, ose validator 72 bajt. **Përpjekje:** 1 orë.

### K-05 — `LIKE` pa escape i `%` dhe `_` · Low
- **Sink:** `catalog/router.py:431`, `crm/router.py:116`, `clearing/router.py:298`, `sales/router.py:645,647` (`ilike(f"%{q}%")`). Vlera lidhet si parametër (nuk ka SQL injection), por përdoruesi mund të futë `%`/`_` për të ndryshuar kuptimin e kërkimit ose për modele të ngadalta. `q` kufizohet në 100 karaktere.
- **Zgjidhje:** `column.icontains(q, autoescape=True)`. **Përpjekje:** 1 orë.

### K-06 — PII e pandryshueshme në `audit_events` · Medium
- **Sink:** `models/crm.py:20` `__audited__ = True` pa `__audit_exclude__`; `core/audit.py` `_snapshot`/`_diff` ruan të gjitha kolonat (`id_number`, `email`, `phone`, `address`, `notes`) në `before/after`. Trigger-i `trg_audit_events_immutable` bllokon UPDATE/DELETE.
- **Ndikim:** nuk mund të përmbushet kërkesa për fshirje/anonimizim të një klienti pa kapërcyer trigger-in. Kushdo me `audit:read` (Admin) lexon identitetet e plota. (Konfirmim ligjor: jashtë kodit.)
- **Zgjidhje:** audit-i të ruajë për fushat PII vetëm "ndryshoi" ose një hash/maskë (`__audit_mask__ = {"id_number","email","phone","address","notes"}`), ose pseudonimizim me çelës të ruajtur veçmas. Procedurë e dokumentuar për anonimizim të kontrolluar.
- **Përpjekje:** 1 ditë.

### K-07 — Lista pa pagination · Low–Medium
- **Sink:** `sales/router.py:317` (`list_sales`), `catalog/router.py:406` (`list_units`), `inventory/router.py:168` (`list_reservations`), `design/router.py:173` (`list_requests`), `collections/router.py:100` (`list_installments`), `portal/router.py:449,557`. Nuk kanë parametër `limit`; `list_customers` e ka (`le=500`). Të gjitha janë pas autentikimit.
- **Ndikim:** një përdorues i autentikuar (ose një llogari e komprometuar) mund të shkaktojë përgjigje të mëdha; ngarkesë në DB/memorie kur të dhënat rriten. **Needs verification:** madhësia reale e tabelave dhe nëse ka kufi në nivel proxy.
- **Zgjidhje:** `limit/offset` ose kursor me `le=500` në të gjitha listat. **Përpjekje:** 0.5–1 ditë.

### K-08 — Mungesa e header-ave anti-framing · Medium · **konfirmuar live** (= F-06)
- `curl -I` mbi `/sq/login`: asnjë `X-Frame-Options` / `Content-Security-Policy` / `frame-ancestors`. Faqet `/portal` dhe `(app)` mund të vendosen në `<iframe>` (clickjacking mbi veprime si miratime, pagesa).
- **Zgjidhje:** shih F-06. **Përpjekje:** 0.5 ditë.

### K-09 — Kufiri i zip bomb mbështetet te madhësitë e deklaruara · Low · needs verification
- **Sink:** `modules/onboarding/xlsx.py:46-47` kontrollon `sum(i.file_size)` nga header-at e arkivit; një arkiv me header të falsifikuar mund të deklarojë madhësi të vogël. Python `zipfile` lexon madhësinë e vërtetë gjatë `read()`, kështu që rrezik real kërkon provë. Kufiri i skedarit 10 MB zbut ndikimin.
- **Zgjidhje:** lexim i kufizuar (`zf.open(n).read(LIMIT+1)`) për çdo pjesë. **Përpjekje:** 1 orë.

### K-10 — JWT pa `aud`/`iss`, HS256 · Low
- **Sink:** `core/security.py:56-73, 79-85`. Kërkohen `sub, jti, version, iat, exp`; nuk ka `aud`/`iss`. Rrezik praktik i ulët: një shërbim, një sekret, dhe çdo token verifikohet edhe kundrejt tabelës `login_sessions`.
- **Zgjidhje:** shto `iss`/`aud` nëse do të shtohen shërbime të tjera me të njëjtin sekret. **Përpjekje:** 1 orë.

---

## 3. Analiza sipas klasës

### 1. SQL injection — PASS
- **Rruga e testuar:** çdo parametër `q`, `sort`, filtra, import XLSX/CSV.
- **Evidencë:** i vetmi SQL i papërpunuar nga kodi i aplikacionit është `core/ratelimit.py:18-30` (parametra të lidhur `:key`, `:limit`) dhe `app/seed.py:1352` (`TRUNCATE` me emra nga `pg_tables`, CLI i mbrojtur nga `MESSAJ_RESET_CONFIRM`). Renditja dinamike: i vetmi parametër `sort` është `Literal[...]` (`public/router.py:365`), pra whitelist. Nuk ka `order_by(getattr(...))`.
- **Second-order:** importet (`onboarding/inventory.py`, `mapping.py`) kalojnë nga ORM. Emrat e skedarëve nuk hyjnë në SQL.
- Shih K-05 për `LIKE`.

### 2. XSS — PASS
- **Sink-et:** `dangerouslySetInnerHTML` ekziston vetëm te `app/[locale]/layout.tsx:48` me `THEME_SCRIPT` konstant (`components/theme/theme-script.ts`), pa input të përdoruesit. Nuk ka `innerHTML`, `eval`, `document.write`, `javascript:`. React i escape-on emrat e klientëve/shënimet.
- **SVG:** `modules/design/assets.py:57-83, 128-150`: allowlist e tag-eve (`svg, g, path, polygon, …, text, tspan`; **jo** `script`, `foreignObject`, `style`, `a`, `image`, `use`), allowlist atributesh, vlera vetëm `[a-zA-Z0-9.,# +%()-]+` dhe pa `url`; `forbid_dtd=True`. SVG shërbehet me `Content-Security-Policy: default-src 'none'; sandbox`, `nosniff` (`assets.py:766-769`). Imazhet ri-enkodohen me Pillow.
- **URL-t e përmbajtjes publike:** `admin/router.py:30-56` kërkon `^https://` (pa `javascript:`/`data:`).
- **PDF:** `design/pdf.py:386` escape-on `\ ( )` në vargjet PDF.
- **Mbetet:** pa CSP si shtresë e dytë (K-08).

### 3. CSRF dhe clickjacking — PARTIAL
- **Cookie:** `login/actions.ts:72-78` `httpOnly`, `sameSite=lax`, `secure` në production, `path=/`. Tokeni nuk ruhet në `localStorage` (localStorage përdoret vetëm për tema, favorite, sidebar).
- **CSRF:** mutimet që përdorin cookie kalojnë përmes Server Actions (Next.js kontrollon `Origin`) ose route handlers `POST` (`/api/onboarding/*`, `/api/architecture`). Me `SameSite=lax`, POST nga site tjetër nuk e dërgon cookie-n. API-ja pranon vetëm `Authorization: Bearer`, jo cookie, pra nuk ka CSRF drejtpërdrejt mbi API. Nuk ka token CSRF të dedikuar. **Needs verification:** `serverActions.allowedOrigins` pas proxy-së së prodhimit.
- **Clickjacking:** **FAIL** (K-08).

### 4. SSRF — PASS
- Thirrjet e vetme server-side drejt URL-së: `integrations/alpha/live.py:34-36` (URL nga konfigurimi `ALPHA_BASE_URL`, HTTPS i detyruar nga `config.py` validator, jo nga përdoruesi), `core/mail.py` (SMTP nga konfigurimi), `core/storage.py` (S3 endpoint nga konfigurimi). Web: `fetch(`${API_URL}…`)` me shtigje të validuara me regex/UUID (`api/onboarding/[...path]/route.ts:10-21`). Asnjë media-nga-URL, asnjë webhook.
- **Rrezik i mbetur:** `ALPHA_BASE_URL` nga ENV; kush kontrollon ENV ka mbi aplikacionin kontroll më të madh se SSRF.

### 5. Parsera — PASS (me K-09)
- XML/DOCX/XLSX: `defusedxml` + `forbid_dtd` (`design/assets.py:15`, `onboarding/templates.py:21`, `xlsx.py:19`). Arkiv: `MAX_ENTRIES=200`, `MAX_UNCOMPRESSED=60 MB`, skedar maksimal 10 MB (`config.py`). `Image.open(..., formats=[PNG,JPEG,WEBP])`, kufi `w*h ≤ 24M` dhe kapje e `DecompressionBombError` (`assets.py:128-150`). Nuk ka parser PDF (vetëm kontrolle të firmës/markerëve).

### 6. Skedarë — PASS
- **Çelësat S3:** `private/documents/{uuid}`, `{space}/{project_id}/{uid}`, `imports/{company}/{uid}`, `contract-templates/{company}/{uid}.docx` (`documents/router.py:215`, `design/assets.py:366`, `onboarding/router.py:146,455`): asnjë pjesë nga emri i skedarit, pra nuk ka traversal. Emri origjinal ruhet vetëm si metadata (`[-255:]`).
- **MIME/extension:** `documents/scanner.py:36-47` kërkon firmë + prapashtesë të përputhur. Kufij madhësie: lexim `file.read(limit+1)` në çdo ngarkim.
- **Shërbimi:** `Content-Disposition` me `filename*=UTF-8''` të kuotuar, `nosniff`, `Cache-Control: private, no-store`; portali pastron emrin (`portal/router.py:~385`).
- **Presigned URLs:** `core/storage.py:28-47` ekzistojnë por **nuk përdoren**; asnjë URL i drejtpërdrejtë i S3 nuk dërgohet te klienti.
- **Akses publik:** vetëm asetet `published` të llojeve publike (`design/assets.py:1093-1097`, `public/*`). Kontratat/dokumentet e klientëve nuk kanë rrugë publike.
- Shih F-07 (skaner `basic`).

### 7. Command injection / SSTI — PASS
- Nuk ka `subprocess`, `os.system`, `shell=True`, `eval`, `exec`, `pickle`, `yaml.load` në `apps/api/app`. Kontratat: `onboarding/templates.py:108-130` zëvendëson placeholder-ët me `escape()` XML, pa motor template (Jinja etj.), pra pa SSTI. Parametri i përdoruesit nuk bëhet shembull i pjesës së XML.

### 8. Autorizimi — PARTIAL
- **BFLA:** 195/195 rrugë me guard (test regresioni i ri: `test_every_route_has_a_server_side_guard`, kalon). Matrica e lejeve: `core/rbac.py`.
- **BOLA e kontrolluar (mostër e plotë e shtigjeve që marrin ID):** sale (`sales/router.py:429-434, 479-487`), kontratë (`:506-745`), arkëtim dhe reversal (`collections/router.py:175-200`), rezervim (`inventory/router.py:225-310`, plus `agent_id` për SALES_AGENT), klient (`crm/router.py:201-296` përmes `customers_access`), dokument (`documents/router.py:315`, `document_scope`), portal (`portal/router.py:360-375`: pronësi + `customer_visible`; 404 i pandashëm). Të gjitha përdorin `require_record(...)`/`*_access(user)`.
- **Mass assignment:** `CustomerIn` nuk ka `owner_id`/`company_id`; `UserPatch` lejon `role`, por vetëm për `users:manage`; `ProjectPublicIn` përdor listë të bardhë çelësash (`catalog/router.py:243-262`). `PATCH /customers/{id}` zëvendëson të gjitha fushat (një fushë që mungon bëhet `None`; rrezik humbjeje të dhënash, jo siguri).
- **Ngritje privilegjesh:** ndryshimi i rolit fshin grant-et dhe vendos `project_restricted` për ENGINEER/SITE_ARCHITECT (`admin/router.py:149-155`); admini nuk mund t'i ulë rolin vetes; roli lexohet nga DB në çdo kërkesë.
- **Gjetje:** K-02. Provë pozitive: `test_viewer_cannot_mutate_anything` (kalon).
- **Architect jashtë kërkesave të veta:** **needs verification**. `PUT /design-requests/{id}/architecture` dhe `POST …/comments` kërkojnë vetëm `design:read` në dekoratë (`design/router.py:318, 368`); kontrolli i pronësisë duhet të jetë në trup. Nuk e ndoqa deri në fund; shto test matricë rol × kërkesë.

### 9. JWT / sesione — PASS
- Algoritmi fiksohet në verifikim (`algorithms=[s.jwt_algorithm]`); `exp`, `iat`, `jti`, `sub`, `version` të detyrueshëm. Provuar: `alg=none` dhe token me `role=ADMIN` të ndryshuar kthejnë 401 (`test_jwt_alg_none_and_tampered_roles_are_rejected`); pas `logout` tokeni është i vdekur (`test_token_is_dead_after_logout`).
- Session fixation: token i ri me `jti` të ri në çdo login; sesioni ruhet server-side. Replay: i kufizuar nga idle-timeout 15/5 min dhe `session_version`.
- `JWT_SECRET` hardcoded si placeholder refuzohet jashtë development (`config.py:140-141`). Në `.env` lokal përdoret placeholder-i (F-01). K-10 për `aud/iss`.

### 10. Logjika e biznesit dhe race conditions — PARTIAL
Testet paralele lokale (`tests/security/test_attack_review.py`, bazë `messaj_test`):

| Skenari | Test | Rezultati |
|---|---|---|
| 6 shitje paralele mbi të njëjtën njësi | `test_parallel_sales_same_unit_exactly_one_wins` | **PASS**: 1 sukses, të tjerat `Conflict` |
| Rezervim kundrejt shitjes paralele | `test_parallel_reserve_vs_sale_never_both` | **PASS**: jo të dyja |
| 8 pagesa me të njëjtin `idempotency_key` | `test_parallel_same_idempotency_key_creates_one_receipt` | **PASS**: 1 arkëtim |
| 4 pagesa me çelësa të ndryshëm që tejkalojnë borxhin | `test_parallel_distinct_keys_cannot_overpay` | **PASS**: 1 kalon, totali ≤ borxhi |
| 5 reversal paralele të të njëjtit arkëtim | `test_parallel_reversal_of_same_receipt_creates_one_reversal` | **PASS**: 1 reversal |
| Release kundrejt shitjes paralele | `test_release_vs_sale_does_not_deadlock` | **FAIL të pritur** → K-01 |
| Rezervim i skaduar pa job | `test_expired_active_reservation_blocks_unit_until_job_runs` | **PASS (karakterizim)**: njësia mbetet e bllokuar derisa të ekzekutohet job-i → F-04 |

- **Sinkronizim AlphaWeb:** `enqueue` përdor `ON CONFLICT DO NOTHING` mbi `idempotency_key` (`alpha/outbox.py:28-55`), dispatcher me `skip_locked`; live inert. Nuk ka test paralel për dispatcher-in dyfish (shto: dy workers njëkohësisht → 1 thirrje adapteri).
- **Replay i veprimeve të miratuara:** `discount-decision`, `contracts/sign` kontrollojnë gjendjen brenda lock-ut (`_lock_active`, `_lock_sale`); **needs verification** për `sign_contract` dhe `revocation-decision` me thirrje të dyfishtë paralele.
- **Skadimi gjatë shitjes:** `create_sale` kyç njësinë dhe rezervimin; `expire_due_reservations` kalon nga `release_reservation` (kyç ndërmjet). Rruga e deadlock-ut: K-01.

### 11. Injektim në eksporte — FAIL (K-03)
- Formula injection: K-03. **CRLF në email:** `core/mail.py:65-69` përdor `EmailMessage`, e cila ngre `ValueError` për header me CR/LF; `To` vjen nga `User.email` (EmailStr/regex), `Subject` është tekst fiks i aplikacionit. PASS.
- **Log injection:** vetëm 3 thirrje `logging` me mesazhe konstante (`auth/router.py:204,237`). Nuk ka input të përdoruesit në log nga aplikacioni; uvicorn access-log shkruan shtegun/query (shih K-11).

### 12. Open redirect / host poisoning — PASS
- `login/actions.ts:17-22` `safeNext()` pranon vetëm shtigje relative që nisin me `/`, jo `//`, pa `\`, ≤300 karaktere. Linku i reset-it/verifikimit ndërtohet nga `MAIL_PUBLIC_URL` (`auth/router.py:~140-155`), jo nga `Host`/`X-Forwarded-Host`; në prodhim SMTP kërkon `https://` (`config.py:129-137`). Tokenat: 256-bit (`secrets.token_urlsafe(32)`), ruhen të hash-uar, njëpërdorimsh, me skadim.

### 13. DoS — PARTIAL
- **Rate limit:** login/register/forgot/reset/MFA/inquiries kanë kovë, por lidhen me IP-në e kontejnerit web (F-03) dhe pa kovë për llogari. OTP: `mfa_counter` pengon replay; përpjekjet OTP kalojnë nga i njëjti rate limit i login-it.
- **Madhësi:** lexime të kufizuara për ngarkime (`file.read(limit+1)`), por brenda procesit (150 MB për video në memorie pa kufi bashkëkohësie).
- **Fjalëkalime të gjata:** K-04 (500). `max_length=128` në skema.
- **Lista pa limit:** K-07. **Raporte:** `reporting/center.py` ka 11 `.all()`/`scalars()`; **needs verification** për kostot e dashboard-it mbi tabela të mëdha.
- **ReDoS:** regex-et e skedarëve (`config.py:~96-108`) nuk kanë kuantifikues të ndërthurur të paqartë (`(?:[_ -][a-z0-9]+)*` ka ndarës të detyrueshëm), nuk u gjet rrezik; modele të tjera `re.*` janë mbi input të kufizuar.
- **Rate limiter vetë:** shkruan në DB në çdo kërkesë (F-20).

### 14. Zbulim informacioni — FAIL
- **Konfirmuar live (GET lokal):** `/docs` → 200, `/api/v1/openapi.json` → 200 (përmban skemën e plotë), `/health` kthen `env`. Kodi: `main.py:42-44, 57-58` (F-05).
- **Gabime:** `DomainError` kthen kod + mesazh të lokalizuar; pa stack trace; FastAPI kthen "Internal Server Error" gjenerik për përjashtime të pakapura. Pa `debug=True`. Source maps: `productionBrowserSourceMaps` nuk është aktivizuar në `next.config.ts` (parazgjedhja: jo). `poweredByHeader: false`. `/metrics`: nuk ekziston.
- **Rrjedhje e vogël:** `auth.invalid_credentials` i njëjtë për përdorues të panjohur/aktiv; dallim kohe (F-16).

### 15. Zinxhiri i furnizimit — PARTIAL
- **Pozitive:** `pip-audit` dhe `npm audit --omit=dev` pastër; lockfile-t me `npm ci`/`uv sync --frozen` në Dockerfile dhe CI; `package.json` pa `preinstall/postinstall`; cloudflared i fiksuar me digest.
- **Mungesa:** `python:3.12-slim`, `node:22-alpine`, `postgres:16-alpine`, `cgr.dev/chainguard/minio:latest` pa digest; asnjë container scanning; asnjë SBOM; dev-deps me `cross-spawn` (F-23). **Variabla CI të ekspozuara te MR nga fork-et:** `workflow.rules` nis pipeline për `merge_request_event`; sekretet e deploy do të jenë të ekspozuar vetëm nëse nuk janë `protected`; **needs verification** në GitLab (cilësime). Dependency confusion: asnjë regjistër privat i konfiguruar në `pyproject.toml`/`.npmrc`, pra rreziku është i ulët; verifiko emrat e paketave në `package.json` për typosquatting (nuk u gjet asnjë i dyshimtë në shqyrtim vizual, nuk u automatizua).

### 16. Privatësia — PARTIAL
- **Në log:** aplikacioni nuk logon PII (3 thirrje, mesazhe konstante). Uvicorn access-log mban shtegun dhe query-n, pra `GET /customers?q=<email|telefon>` e shkruan terminin e kërkimit (K-11, Low). **Needs verification:** formati i log-ut në prodhim.
- **Në audit_events:** K-06.
- **Në URL:** ID-të janë UUID, jo PII; `q` te kërkimi i klientëve (K-11).
- **Eksportet kundrejt lejeve:** `REPORTS` kërkon çifte lejesh (`reporting/center.py:820-841`), `export/{kind}.csv` kontrollon `SALES_READ`/`PAYMENTS_READ`/`CUSTOMERS_READ` për çdo lloj (`reporting/router.py:535, 569, 595`), dhe projektet e kufizuara kalojnë nëpërmjet `project_scoped`. PASS në mostrën e shqyrtuar. **Needs verification:** `/reports/inventory-stats` (`UNITS_READ`, jo i kufizuar sipas projektit) nuk kthen çmime negociuar për roli pa `SALES_READ` (kodi e kontrollon në `center.py:1370`).
- **Dokumente identiteti:** `ID_DOCUMENT` ngarkohet vetëm nga Sales/Admin (`rbac.py` `DOCUMENT_UPLOAD_ROLES`), lexim me `document_scope`; çdo akses regjistrohet (`DocumentAccess`, me IP që është e kontejnerit web, shih F-03).

### K-11 — Termat e kërkimit me PII në query string · Low
- `GET /customers?q=…` (`crm/router.py:105-120`) dërgon emër/email/telefon në URL, pra në access log të uvicorn/proxy. Zgjidhje: log pa query string për këto rrugë, ose `POST /customers/search`. **Përpjekje:** 1 orë.

---

## 4. Plan i rekomanduar (shtesë ndaj `AUDIT.md`)

| Prioriteti | Veprim | ID | Kohë |
|---|---|---|---|
| Sot | Ndal ose siguro tunelin publik dhe ndërro fjalëkalimet demo | F-01 | 30 min |
| Java 1 | `require_customer` për SALES_AGENT | K-02 | 2 orë |
| Java 1 | `csv_safe()` | K-03 | 2 orë |
| Java 1 | Radhë e vetme kyçesh (unit → reservation) + retry për deadlock | K-01 | 3 orë |
| Java 1 | Pre-hash fjalëkalimi | K-04 | 1 orë |
| Java 2 | Pagination në listat kryesore | K-07 | 1 ditë |
| Java 2 | CSP/XFO/HSTS, çaktivizo `/docs` në staging/prod | K-08, F-05 | 0.5 ditë |
| Java 3 | Maskim PII në audit | K-06 | 1 ditë |
| Java 3 | `escape` në `LIKE`, lexim i kufizuar i zip-it | K-05, K-09 | 2 orë |

Pas çdo rregullimi, hiq `xfail` nga testi përkatës (ai do të raportojë XPASS strict derisa ta heqësh).

## 5. Çfarë mbetet pa verifikuar

- Rate-limit dhe IP e klientit në runtime (F-03): duhet provë me dy IP kundrejt stack-ut real; nuk e ekzekutova sepse do të krijonte përpjekje login në DB-në e zhvillimit.
- Rrugët e Architect jashtë kërkesave të veta (klasa 8) dhe replay paralel për `sign_contract`/`revocation-decision` (klasa 10): shtoni testet matricë.
- Dispatcher-i i outbox-it me dy workers njëkohësisht kundrejt mock-ut.
- Cilësimet GitLab (variabla të mbrojtura, fork MRs), proxy-ja e prodhimit, formati i log-ut, madhësia e tabelave.
