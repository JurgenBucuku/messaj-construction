# AUDIT.md — Auditim sigurie i repository-t Messaj Construction

- **Data:** 2026-12-11
- **Modaliteti:** vetëm-lexim. Nuk u modifikua kodi, nuk u bë commit/push. Skedarët e krijuar: `AUDIT.md` dhe `scripts/audit/route_matrix.py`.
- **Çfarë u ekzekutua:** `git`, `grep`, leximi i kodit, dhe një skript lokal që importon `app.main` dhe liston rrugët me varësitë e tyre të autorizimit (nuk lidhet me DB, S3 apo AlphaWeb).
- **U ekzekutua me miratimin e përdoruesit (2026-12-11):** `uvx pip-audit` mbi eksportin e `uv.lock` (pa dev) dhe `npm audit` në `apps/web`. Dërgohen vetëm emra/versione paketash te baza e dobësive.
- **Çfarë NUK u ekzekutua:** `osv-scanner`, `trivy`, `semgrep`, `gitleaks` (nuk janë të instaluar). Pjesa A (histori git) mbetet me regex, jo gitleaks.
- **Sekretet:** nuk u printua asnjë vlerë. Skedari `.env` ekziston lokalisht (jo i gjurmuar nga git); u kontrollua vetëm nëse vlerat janë placeholder-ët e njohur.
- **Shtrirja:** puna u bë mbi *working tree*, jo mbi `HEAD`. Shih gjetjen F-12.

- **Vazhdimi:** shih `ATTACK_REVIEW.md` (seksioni K, 16 klasa sulmesh, me teste lokale në `apps/api/tests/security/`). Gjetjet e reja: K-01…K-11. **Vëzhgim i ri:** konteineri `messaj-devtunnel-tunnel-1` ishte aktiv gjatë auditimit (shih F-01).

---

## 1. Përmbledhje ekzekutive

**Vlerësimi i përgjithshëm i riskut: MESATAR (i pranueshëm për pilot të brendshëm; JO gati për prodhim publik pa mbylljen e gjetjeve High).**

Nuk u gjet asnjë dobësi **Critical** e provueshme nga kodi. Dizajni i sigurisë është mbi mesataren për një projekt në këtë fazë:

- Çdo rrugë (195 të listuara) ka kontroll rolin/lejen në server. Nuk ka endpoint të brendshëm pa autentikim; të vetmet publike janë `/health`, `/public/*` dhe rrjedha auth (`scripts/audit/route_matrix.py`).
- Parandalimi i double-sale/double-reservation është në tre shtresa: `SELECT … FOR UPDATE` mbi njësinë, kontroll statusi brenda lock-ut, dhe indekse unike të pjesshme (`uq_reservations_active_unit`, `uq_sales_open_unit`). Ka teste me thread-e paralele.
- Audit trail append-only me trigger DB (`trg_audit_events_immutable`), arkëtimet pa fshirje (`trg_receipts_no_delete`) dhe korrigjim me `REVERSAL`.
- Ngarkimet: SVG me allowlist shumë të ngushtë, imazhe të ri-enkoduara, `defusedxml`, `Content-Security-Policy: default-src 'none'; sandbox` në skedarët e shërbyer.
- AlphaWeb: adapteri live është **inert** (asnjë operacion i verifikuar), shkrimet live kërkojnë `ALPHA_WRITE_ENABLED`, dhe `ALPHA_MODE=live` refuzohet jashtë prodhimit.

Rreziqet kryesore janë në **konfigurim, operim dhe kufijtë e infrastrukturës**, jo në logjikën e biznesit:

1. **F-01 (High)** Stack-u i zhvillimit niset me përdorues demo (`demo123`, përfshirë Admin) në çdo start dhe ka tunel publik opsional.
2. **F-02 (High)** MFA nuk është i detyrueshëm për asnjë rol si parazgjedhje, edhe për Admin/Finance.
3. **F-03 (High, duhet verifikuar në runtime)** Rate-limiting dhe IP-ja në audit janë të lidhura me IP-në e kontejnerit web, jo të klientit.
4. **F-04 (High)** Nuk ka asnjë planifikues (scheduler): skadimi i rezervimeve, kujtesat, dërgimi i emailit dhe outbox-i Alpha kërkojnë thirrje manuale.

---

## 2. Harta e arkitekturës

### 2.1 Shërbimet

| Shërbim | Teknologji | Porti (host) | Shënim |
|---|---|---|---|
| `web` | Next.js 16.4.6, React 19.3, next-intl | 3002 | Server Actions + route handlers që proxy-jnë drejt API-t; cookie `messaj_token` (httpOnly, sameSite=lax) |
| `api` | FastAPI 0.165, SQLAlchemy 2, Alembic, uvicorn | 8002 | Mbi 195 rrugë nën `/api/v1`; JWT HS256 + tabelë `login_sessions` |
| `db` | PostgreSQL 16 | 5433 | `init.sql` krijon edhe `messaj_test` |
| `minio` | MinIO (`cgr.dev/chainguard/minio:latest`) | 9002 / 9003 | Bucket privat (`mc anonymous set none`) |
| `mailpit` | profil `mail` | 127.0.0.1:8025 | Vetëm lokal |
| `tunnel` | cloudflared (`infra/dev-tunnel`) | — | Ekspozon vetëm `web`, jo API/DB/MinIO |

### 2.2 Rrjedha e auth dhe RBAC

- Hyrje: `POST /auth/login` (OAuth2 form + `otp`). bcrypt (`core/security.py:27`), rate-limit për IP, MFA TOTP opsional (`modules/auth/mfa.py`, çelës Fernet, mbrojtje replay me `mfa_counter`, kode rikuperimi të hash-uar).
- Sesioni: JWT me `sub`, `jti`, `version`, `exp`. Çdo kërkesë verifikon rreshtin në `login_sessions` (skadim absolut 480 min, **idle 15 min / 5 min për rolet me pagesa ose shitje**), `is_active` dhe `session_version`. Pra tokeni nuk mjafton vetë.
- Roli lexohet nga DB në çdo kërkesë, jo nga claim-i i tokenit.
- RBAC: `core/rbac.py` (9 role, ~60 leje). `require(Permission.X, project_scoped=...)` në çdo endpoint. Përdoruesit e kufizuar (ENGINEER, SITE_ARCHITECT, ose `project_restricted`) refuzohen në çdo endpoint që nuk deklaron `project_scoped=True` (default i sigurt).
- Shtrirja sipas të dhënave: `modules/access.py` (`sales_access`, `customers_access`, …), `ProjectGrant`/`UnitGrant`. Sales Agent shikon vetëm shitjet/rezervimet ku është `agent_id`.

### 2.3 Të dhëna, storage, jobs

- Skema: UUID PK, `NUMERIC(14,2)`, enum si `VARCHAR+CHECK`, 17 migrime (`20261122_0001` … `20261209_0017`).
- S3: `core/storage.py`. Dokumentet dhe asetet shërbehen **nëpërmjet API-t** pas kontrollit të autorizimit. Funksionet `presigned_upload/download` ekzistojnë por **nuk thirren askund** (kod i vdekur).
- Kontratat DOCX: `modules/onboarding/templates.py` (zip i kufizuar, `defusedxml`, `escape()` mbi vlerat).
- Jobs: **nuk ka planifikues**. Funksionet ekzistojnë (`collections/service.py` → `expire_due_reservations`, `integrations/alpha/service.py::run_dispatch`, `python -m app.core.mail`) por thirren vetëm nga endpoint-e manuale (`POST /notifications/run`, `POST /integrations/alpha/dispatch`) ose CLI.

### 2.4 Integrime: të verifikuara vs të simuluara

| Integrim | Statusi | Evidencë |
|---|---|---|
| AlphaWeb — adapteri `mock` | **I simuluar** (parazgjedhja `ALPHA_MODE=mock`) | `integrations/alpha/mock.py` |
| AlphaWeb — adapteri `live` | **I paverifikuar, inert**: `capabilities()` kthen bosh; çdo operacion ngrre `UnsupportedOperation`; `ping` bën vetëm GET HTTPS | `integrations/alpha/live.py:34-60` |
| AlphaWeb — outbox transaksional + idempotency key | **I implementuar** dhe testuar kundër mock-ut | `alpha/outbox.py:28-55`, `tests/test_alpha_outbox.py` |
| S3/MinIO | **I vërtetë** në zhvillim (MinIO). Konfigurimi i prodhimit s'është verifikuar | `core/storage.py`, `infra/minio/minio-init.sh` |
| SMTP | Kodi ekziston, `MAIL_MODE=disabled` si parazgjedhje; SMTP kërkon TLS+kredenciale në prodhim | `core/config.py:129-138` |
| ClamAV | Opsional; parazgjedhja është `basic` | `core/config.py:111` |
| Konvertim CAD | Nuk ekziston (`cad_converter="none"`) | `core/config.py:92` |

**Asnjë shkrim financiar real drejt AlphaWeb nuk është i mundur me kodin aktual.** Kjo është e dëshirueshme dhe duhet ruajtur deri në verifikimin me kompani testi.

---

## 3. Scorecard

| Zona | Statusi | Shënim i shkurtër |
|---|---|---|
| A. Sekrete dhe kredenciale | **PARTIAL** | Asnjë sekret real në kod/histori (skanim me regex, jo gitleaks). Por vlera parazgjedhëse të dobëta (`messaj/messaj`, `demo123`) në compose dhe seed; `.env` lokal përdor placeholder-ët. |
| B. Autentikim dhe sesione | **PARTIAL** | bcrypt, sesione të revokueshme, idle timeout, reset me token të hash-uar: mirë. MFA jo i detyrueshëm; nuk ka kyçje për llogari; 500 për fjalëkalim >72 bajt. |
| C. Autorizim dhe RBAC | **PASS (me rezerva)** | 100% e rrugëve kanë guard server-side; scoping i fortë. Mungon test automatik që mbulon *çdo* rrugë × rol. |
| D. Input dhe web security | **PARTIAL** | Validim, SVG, DOCX, XML: shumë mirë. Mungojnë CSP/HSTS/X-Frame-Options në web; CSV pa mbrojtje formula; skaner `basic` si parazgjedhje. |
| E. Integritet financiar dhe inventari | **PASS** | Lock + indekse unike + idempotency + reversal + trigger. Hapësira: nuk ka planifikues; `UPDATE` mbi `receipts` nuk bllokohet nga DB. |
| F. Mbrojtja e të dhënave dhe logging | **PARTIAL** | Bucket privat, `password_hash`/`mfa_secret` të përjashtuara nga audit. Nuk ka enkriptim at-rest të konfiguruar në kod, politikë retention, as maskim të sistemuar të PII në log. |
| G. Varësitë | **PASS (prod) / PARTIAL (dev)** | `pip-audit` (124 paketa nga `uv.lock`, pa dev): asnjë dobësi e njohur. `npm audit --omit=dev`: 0. Vetëm dev-deps: `cross-spawn` (critical, tranzitiv, vetëm Windows) dhe `minimatch` (low), me fix të disponueshëm. `osv-scanner` nuk është i instaluar. |
| H. Kontejnerë dhe infrastrukturë | **PARTIAL** | Të dy imazhet non-root, multi-stage. Pa `HEALTHCHECK`, pa limite burimesh, porte në `0.0.0.0` me kredenciale default, `:latest` për MinIO. |
| I. CI/CD dhe Git | **PARTIAL** | SAST + secret detection + dependency scanning (templates GitLab). Pa container scanning; jobet deploy janë placeholder; mbrojtja e branch/tag nuk verifikohet nga kodi. |
| J. Vëzhgueshmëria dhe incidentet | **FAIL** | Pa error tracking, pa alerting, log minimal, `/health` pa kontroll DB, `/docs` pa autentikim në çdo mjedis. |

---

## 4. Gjetjet

Çdo gjetje është e provuar në kod, përveç atyre të shënuara **needs verification**.

### Critical

Asnjë.

### High

#### F-01 — Seed demo me fjalëkalime të njohura në çdo start të stack-ut + tunel publik
- **Vendndodhja:** `docker-compose.yml:59`, `apps/api/app/seed.py:21`, `seed.py:1360`, `infra/dev-tunnel/start.ps1`, `.env` (lokal).
- **Ndikim:** `docker compose up` ekzekuton `python -m app.seed` në çdo start. Krijon 6 përdorues staff (përfshirë `admin@messaj.demo`) me fjalëkalim `demo123`. Guard-i refuzon vetëm `APP_ENV=production` (`seed.py:1360`); në `staging` seed-i lejohet. Skripti `start.ps1` hap një URL publik `trycloudflare.com` mbi të njëjtin stack. Rezultat: kushdo që merr URL-në mund të hyjë si Admin. Në `.env` lokal, `JWT_SECRET` është placeholder-i i njohur. Falsifikimi i JWT-së bllokohet nga kërkesa për rresht `login_sessions` me `jti` të vlefshëm, por kjo është mbrojtje dytësore.
- **Evidencë (e maskuar):** `command: ["sh","-c","alembic upgrade head && python -m app.seed && uvicorn …"]`; `DEMO_PASSWORD = "<6 shkronja>"`; `.env: JWT_SECRET=<placeholder i njohur>`.
- **Zgjidhje:** (1) Seed-i të nisë vetëm me flag të qartë (`SEED_DEMO=true`), jo në `command` të parazgjedhur. (2) Refuzo seed-in kur `APP_ENV` nuk është `development`/`test`, ose kur `PUBLIC_SITE_URL` nuk është localhost. (3) `start.ps1` të refuzojë nisjen nëse admin demo ekziston, ose të kërkojë konfirmim dhe fjalëkalime të rastësishme të gjeneruara për sesionin. (4) Gjenero `JWT_SECRET` të rastësishëm në `.env` lokal.
- **Përpjekje:** 2–4 orë.

#### F-02 — MFA nuk është i detyrueshëm për rolet e privilegjuara
- **Vendndodhja:** `apps/api/app/core/config.py:32` (`mfa_required_roles: list[str] = []`), `.env.example`, `docs/implementation-status.md:23`.
- **Ndikim:** Admin (të gjitha lejet), Finance (regjistron/korrigjon pagesa, menaxhon integrimin) dhe Sales Manager (miraton zbritje, anulon shitje) hyjnë vetëm me fjalëkalim. Një fjalëkalim i vjedhur = akses financiar i plotë. Kodi i MFA-së është i mirë (Fernet, replay protection, kode rikuperimi), thjesht i çaktivizuar.
- **Zgjidhje:** Në prodhim/staging, `MFA_REQUIRED_ROLES=["ADMIN","FINANCE","SALES_MANAGER"]`. Shto validim në `_guard_production` që e refuzon nisjen nëse lista është bosh kur `app_env=production`. Nëse roli kërkon MFA dhe përdoruesi s'e ka, drejtoje në enroll në vend të 401 të heshtur.
- **Përpjekje:** 2–3 orë.

#### F-03 — Rate-limit dhe IP e audit-it lidhen me kontejnerin web, jo me klientin *(needs verification në runtime)*
- **Vendndodhja:** `apps/api/app/core/ratelimit.py:14`, `apps/web/src/app/[locale]/login/actions.ts:60-70`, `docker-compose.yml:59`, `apps/api/app/core/audit.py:181`.
- **Ndikim:** Server Action `login` e thërret API-n pa e përcjellë IP-në e klientit. Uvicorn me `--proxy-headers` beson `X-Forwarded-For` vetëm nga `127.0.0.1` (parazgjedhja e `--forwarded-allow-ips`), pra API shikon IP-në e kontejnerit `web` për **të gjithë** përdoruesit. Pasojat: (a) kovë e përbashkët 20 login/min për gjithë botën, pra një sulmues me 20 kërkesa/min bllokon hyrjen e çdo përdoruesi (DoS i hyrjes); (b) i njëjti kufi vlen për regjistrim, forgot/reset, inquiries publike; (c) `audit_events.ip` dhe `document_access.ip` regjistrojnë IP-në e brendshme, pra audit-i ka vlerë të ulët për hetim. Rutat `/api/documents/*` dhe `/api/portal-documents/*` përcjellin `X-Forwarded-For` të klientit pa e validuar, por API e injoron për shkak të parazgjedhjes.
- **Zgjidhje:** (1) Konfiguro proxy-n e vërtetë (Caddy/Nginx/Cloudflare) të vendosë një header të besuar. (2) Në `web`, përcille IP-në nga ai header në API. (3) Në API, `--forwarded-allow-ips` të listojë vetëm subnet-in e web/proxy. (4) Shto kufi të dytë **për llogari** (email) me back-off progresiv, jo vetëm për IP. (5) Test: dy klientë me IP të ndryshme nuk ndajnë kovën.
- **Përpjekje:** 0.5–1 ditë.

#### F-04 — Mungon planifikuesi për punët kritike të biznesit
- **Vendndodhja:** `modules/collections/service.py:119`, `modules/integrations/alpha/service.py:199`, `modules/collections/router.py:262`, `modules/integrations/alpha/router.py:219`; asnjë `scheduler`/`cron`/`worker` në `docker-compose.yml` ose CI.
- **Ndikim:** Rezervimet që skadojnë, kujtesat e arkëtimeve, emailet dhe dërgimi i outbox-it varen nga një njeri që shtyp një buton. Rezervimet e skaduara mund të vazhdojnë të bllokojnë njësi; mesazhet e paguara/të pakonfirmuara qëndrojnë në radhë pa alarm. Kodi është idempotent me qëllim (`ON CONFLICT DO NOTHING`), kështu që zgjidhja është e sigurt.
- **Zgjidhje:** Shërbim `worker` (i njëjti imazh API) që thërret `run_notifications` dhe `run_dispatch` çdo 1–5 min, ose cron i hostit. Metrikë "vonesa e job-it". **Needs verification:** nëse `reserve_unit` e trajton një rezervim aktiv të skaduar si të lirë pa pritur job-in.
- **Përpjekje:** 0.5 ditë.

### Medium

#### F-05 — OpenAPI/Swagger publike në çdo mjedis; `/health` zbulon `APP_ENV`
- **Vendndodhja:** `apps/api/app/main.py:42-44, 57-58`.
- **Ndikim:** `/docs`, `/redoc`, `/api/v1/openapi.json` pa autentikim japin hartën e plotë të sipërfaqes së sulmit. Porti 8002 është i publikuar në host.
- **Zgjidhje:** `docs_url=None, redoc_url=None, openapi_url=None` kur `app_env in ("staging","production")`, ose mbroji me leje. `/health` të kthejë vetëm `{"status":"ok"}`; shto `/ready` që kontrollon DB.
- **Përpjekje:** 1 orë.

#### F-06 — Mungojnë header-at e sigurisë në web (CSP, HSTS, X-Frame-Options, Referrer-Policy)
- **Vendndodhja:** `apps/web/next.config.ts` (nuk ka `headers()`); `apps/web/src/proxy.ts` vendos vetëm `X-Robots-Tag`; `apps/web/src/app/[locale]/layout.tsx:48` përdor `dangerouslySetInnerHTML` për skriptin e temës (përmbajtje statike, jo risk i drejtpërdrejtë, por kërkon nonce/hash nën CSP).
- **Ndikim:** Faqet nuk kanë mbrojtje nga clickjacking dhe nuk kanë shtresë të dytë kundër XSS. Ky është portal me të dhëna financiare dhe identitet. Cookie-ja është mirë (`httpOnly`, `sameSite=lax`, `secure` në production).
- **Zgjidhje:** `headers()` në `next.config.ts` me `Content-Security-Policy` (me nonce për skriptin e temës), `Strict-Transport-Security`, `X-Frame-Options: DENY` / `frame-ancestors 'none'`, `X-Content-Type-Options`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`. Të paktën në `/portal` dhe `(app)`.
- **Përpjekje:** 0.5 ditë (me testim të GSAP/inline styles nën CSP).

#### F-07 — Skaneri i dokumenteve është `basic` si parazgjedhje; CAD/video skanohen vetëm për EICAR
- **Vendndodhja:** `core/config.py:111`; `modules/documents/scanner.py:48-61`; `modules/design/assets.py` (`inspect_source`).
- **Ndikim:** `basic` kontrollon firmën, EICAR dhe marker-at PDF aktivë. Nuk është antivirus. Dokumentet e klientëve (kontrata, ID) ruhen me atë skaner nëse `DOCUMENT_SCANNER` nuk ndryshohet. Nuk ka asnjë guard që e detyron `clamav` në prodhim. DWG/DXF/MP4 ruhen byte-për-byte.
- **Zgjidhje:** Në `_guard_production`, kërko `document_scanner="clamav"` dhe `clamav_host`. Shërbim `clamav` në compose të staging. Vendosi skedarët CAD/video në karantinë deri në skanim.
- **Përpjekje:** 0.5 ditë.

#### F-08 — Injektim formule në eksportet CSV
- **Vendndodhja:** `modules/reporting/router.py:523-540`, `modules/reporting/center.py:947-955`, `modules/onboarding/router.py:214, 383`.
- **Ndikim:** Vlera si `=HYPERLINK(...)` në emër klienti, shënim, referencë banke ose mesazh kontakti, kur hapen në Excel nga Finance/Admin, ekzekutohen si formulë. `POST /public/inquiries` pranon tekst nga anonimë. **Needs verification:** cilat fusha të përdoruesit hyjnë realisht në eksporte.
- **Zgjidhje:** Funksion `csv_safe(v)` që prefikson `'` kur vlera fillon me `= + - @ \t \r`; përdore në të gjithë `csv.writer` dhe në XLSX-in (`exporters.py`).
- **Përpjekje:** 2 orë.

#### F-09 — Fjalëkalim >72 bajt shkakton HTTP 500 *(konfirmuar lokalisht)*
- **Vendndodhja:** `core/security.py:27-28`; limiti i skemës është 128 karaktere (`auth/router.py:179, 272`, `admin/router.py` `UserIn`).
- **Ndikim:** `bcrypt 5.0.0` ngre `ValueError` për >72 bajt (`verify_password` e kap, `hash_password` jo). Regjistrim/reset/krijim përdoruesi me fjalëkalim të gjatë ose me shumë karaktere jo-ASCII kthen 500. Siguri e ulët, por zbulon trajtim gabimesh dhe mund të përdoret për zhurmë.
- **Zgjidhje:** Pre-hash (SHA-256 + base64) para bcrypt, ose kufizim në 72 *bajt* në validator; ose kalim në Argon2id.
- **Përpjekje:** 1–2 orë.

#### F-10 — Konfigurimi i compose ekspozon DB, MinIO dhe API në të gjitha ndërfaqet me kredenciale default
- **Vendndodhja:** `docker-compose.yml:13` (Postgres), `:28` (MinIO + console), `:60` (API), default `messaj/messaj`, `messaj/messaj-secret`; `:23, :32` imazhe `:latest`; asnjë `healthcheck`/`mem_limit` për `api`/`web`/`minio`; `apps/api/Dockerfile` dhe `apps/web/Dockerfile` pa `HEALTHCHECK`.
- **Ndikim:** Në rrjet të përbashkët (zyrë, kafene) çdo pajisje arrin Postgres dhe konsolën MinIO me fjalëkalime të njohura. Kjo është konfigurim zhvillimi, por README/CLAUDE.md e prezantojnë si mënyrën standarde të nisjes.
- **Zgjidhje:** `127.0.0.1:${DB_PORT}:5432`, e njëjta për MinIO/API. Pin i imazheve me version+digest. `healthcheck` për `api` (`/health`) dhe `web`. Fjalëkalime të detyrueshme në `.env` për çdo mjedis jashtë dev. Skedar i veçantë `docker-compose.prod.yml` pa porte DB.
- **Përpjekje:** 3–4 orë.

#### F-11 — Zinxhiri CI/CD nuk është i plotë për siguri
- **Vendndodhja:** `.gitlab-ci.yml:84-92` (SAST/secret/dependency), `:94-120` (build), `:122-141` (deploy).
- **Ndikim:** Nuk ka skanim imazhi (Trivy/Grype) ndaj imazheve që shtyhen në registry; nuk ka `pip-audit`/`npm audit` të dukshëm (kjo mund të mbulohet nga template-i, **needs verification** në pipeline-in real); jobet `deploy:*` janë placeholder (`echo`); `deploy:dev` nis automatikisht nga `main` pa gate. Mbrojtja e branch-it `main`, tag-eve `v*` dhe "protected variables" nuk dalin nga kodi. Pipeline-i nuk ekzekuton `alembic downgrade`/up→down→up siç thotë komenti në `api:test`.
- **Zgjidhje:** Shto `container_scanning` (template GitLab) ose Trivy; `semgrep` me rregulla FastAPI/Next; pin imazhet e CI me digest; ruaj sekretet e deploy si variabla `masked`+`protected`; kufizo `deploy:production` në tag të mbrojtur me miratim; migrimet të kalojnë përmes një hapi të vetëm me backup të verifikuar.
- **Përpjekje:** 1 ditë.

#### F-12 — Pjesë kritike të kodit janë të pa-commit-uara; CI nuk i ka testuar
- **Vendndodhja:** `git status`: >50 skedarë të modifikuar dhe të pagjurmuar, përfshirë `apps/api/app/modules/design/{configuration,lifecycle,geometry,svg_import,technical}.py`, migrimet `20261209_0014`–`0017` (përfshirë `login_sessions` që mban kontrollin e sesionit), `tests/test_login_sessions.py`, `tests/test_p04_architecture.py`. `main.py` (i modifikuar) importon `design.configuration` dhe `design.lifecycle`, të cilat nuk ekzistojnë në `HEAD`.
- **Ndikim:** `HEAD` dhe kodi i auditimit nuk janë i njëjti. Kontrolli i sesionit, të cilin ky raport e vlerëson si pozitiv, ekziston vetëm në working tree. Një `git clone` + build nga `main` nuk përputhet me atë që po përdoret. Gjithashtu skedarët `Messaj Construction.txt`/`Messaj Construction2.txt` (transkripte takimesh) janë të pagjurmuar dhe rrezikojnë të hyjnë në commit me `git add .`.
- **Zgjidhje:** Commit/PR i shpejtë për ndryshimet; shto `Messaj Construction*.txt` në `.gitignore` ose zhvendosi jashtë repo-s; kërko CI të gjelbër para merge.
- **Përpjekje:** 1–2 orë.

#### F-13 — Observabilitet i pamjaftueshëm
- **Vendndodhja:** vetëm 3 thirrje `logging` në gjithë API-n (`auth/router.py:204,237`, `design/configuration.py:285`); asnjë Sentry/OpenTelemetry/Prometheus në `pyproject.toml`; `main.py:57` `/health` pa kontroll DB; asnjë handler për `Exception` të pakapur (FastAPI kthen "Internal Server Error" gjenerik — kjo është mirë për rrjedhje, por s'lë gjurmë).
- **Ndikim:** Provimi i hetimit të një incidenti mbështetet vetëm në tabelën `audit_events`. Nuk ka alarm për login të dështuar masiv, outbox `DEAD`, skanim të dështuar, ose job që s'ka ecur.
- **Zgjidhje:** Logim JSON me `request_id` (ekziston në kontekst), redaktim PII, error tracking (Sentry/GlitchTip), metrika dhe alarme (login 401/429, outbox `FAILED/DEAD`, `scanner_unavailable`, vonesa e job-it), `/ready` me DB+S3.
- **Përpjekje:** 1–2 ditë.

### Low

| ID | Titulli | Vendndodhja | Ndikim / zgjidhje | Përpjekje |
|---|---|---|---|---|
| F-14 | Nuk ka kyçje për llogari pas përpjekjeve të dështuara | `auth/router.py:58-80` | Rate-limit është vetëm për IP (shih F-03). Shto numërues dështimesh për përdorues dhe vonesë progresive. | 3 orë |
| F-15 | Ndryshimi i fjalëkalimit/rolit nga Admin nuk anulon sesionet | `admin/router.py:140-165` (nuk rrit `session_version`; `auth/router.py:279` e rrit për reset-in vetjak) | Pas ndryshimit të fjalëkalimit nga Admin, tokenët e vjetër vazhdojnë deri në skadim/idle. Rrit `session_version` dhe fshi `LoginSession` kur ndryshon `password` ose `is_active`. | 1 orë |
| F-16 | Dallim kohe në login (përdorues i panjohur vs fjalëkalim i gabuar) | `auth/router.py:68-70` | Kur përdoruesi nuk ekziston, `verify_password` s'ekzekutohet. Kryej krahasim me hash dummy. | 30 min |
| F-17 | `UPDATE` mbi `receipts` nuk bllokohet nga DB | `migrations/…_0001:987-995` (vetëm `DELETE`) | Pamutabiliteti i arkëtimeve mbështetet te aplikacioni. Shto trigger që bllokon `UPDATE` të `amount`, `sale_id`, `kind`. | 2 orë |
| F-18 | Token JWT me HS256 simetrik dhe jetë absolute 8 orë | `core/config.py:33-34` | I mjaftueshëm kur ka sesion server-side (ka). Dokumentoje; rotullo `JWT_SECRET` me procedurë. | — |
| F-19 | Kod i vdekur për presigned URLs | `core/storage.py:28-47` | Funksionet krijojnë URL me jetë 15 min dhe s'përdoren. Hiqi ose dokumento se nuk duhen thirrur pa kontroll autorizimi. | 15 min |
| F-20 | Rate-limiter shkruan në DB në çdo kërkesë (`DELETE` + upsert) | `core/ratelimit.py:18-30` | Amplifikim ngarkese nën sulm. Kalo në Redis ose në proxy. | 0.5 ditë |
| F-21 | Seed përmban `TRUNCATE` me emra të ndërtuar si f-string | `seed.py:1352` | Emrat vijnë nga `pg_tables`, jo nga përdoruesi, pra jo i shfrytëzueshëm; vetëm shënim për rishikim SAST. | — |
| F-23 | Dev-deps web me dobësi: `cross-spawn` 7.0.0–7.1.0 (critical, command/argument injection në Windows) dhe `minimatch` 11.0.6–11.0.9 (low) | `apps/web/package-lock.json` (tranzitive) | Nuk futen në imazhin prod (`--omit=dev` = 0), por prekin makinat e zhvilluesve Windows. `npm audit fix`. | 15 min |
| F-22 | Versione varësish pa kufi të sipërm në `pyproject.toml` | `apps/api/pyproject.toml` | `uv.lock` i fikson; rrezik vetëm nëse `--frozen` hiqet. | — |

### Çfarë u kontrollua dhe u gjet e saktë (pa gjetje)

Këto janë të rëndësishme për të mos u prishur në ndryshime të ardhshme:

- **RBAC server-side:** 195/195 rrugë. Endpoint-et `PUT /architecture/{asset_id}` dhe `PUT/POST /design-requests/{id}/…` kërkojnë vetëm `*:view/read` në dekoratë, por kryejnë kontroll shtesë në trup (`design/assets.py:709-717`); u verifikua për të parin, jo për të gjitha rastet e `design/router.py:318,368`.
- **Pa SQL injection:** i vetmi SQL i papërpunuar është `ratelimit.py`, me parametra të lidhur.
- **Pa `eval/exec/pickle/subprocess/shell`** në `apps/api/app`.
- **XML:** çdo parsim përdor `defusedxml`, `forbid_dtd=True`.
- **Hapja e redirect:** `safeNext()` në `login/actions.ts:17-22`.
- **Regjistrimi:** krijon vetëm `CUSTOMER`, përgjigje identike për email ekzistues, honeypot, hash i tokenit të verifikimit.
- **Portal:** `GET /portal/documents/{id}/download` filtron `customer_visible`, `AVAILABLE`, pronësinë; 404 i pandashëm.
- **Audit:** `password_hash`, `mfa_secret`, `recovery_hashes` janë të përjashtuara nga snapshot-et.
- **Idempotency e pagesave:** advisory lock + krahasim i të gjitha fushave (`sales/service.py:466-486`); ripërdorim me të dhëna të ndryshme kthen 409.

---

## 5. Quick wins (nën 1 ditë) dhe plan 30-ditor

### Quick wins

| # | Veprim | Gjetja | Kohë |
|---|---|---|---|
| 1 | Çaktivizo `/docs`, `/redoc`, `openapi.json` jashtë dev; thjeshto `/health` | F-05 | 1 orë |
| 2 | `MFA_REQUIRED_ROLES` për Admin/Finance/Sales Manager + guard në `_guard_production` | F-02 | 2 orë |
| 3 | Hiq `app.seed` nga `command` i compose; kërko `SEED_DEMO=true` | F-01 | 1 orë |
| 4 | Lidh porte DB/MinIO/API me `127.0.0.1` | F-10 | 30 min |
| 5 | `csv_safe()` në të gjitha eksportet | F-08 | 2 orë |
| 6 | Pre-hash ose kufi 72 bajt për fjalëkalimin | F-09 | 1 orë |
| 7 | Header-a bazë (`X-Frame-Options`, `nosniff`, `Referrer-Policy`, HSTS) në `next.config.ts` | F-06 | 1 orë |
| 8 | Commit i ndryshimeve të mbetura; `.gitignore` për `Messaj Construction*.txt` | F-12 | 1 orë |
| 9 | `session_version += 1` kur Admin ndryshon fjalëkalim/deaktivizon | F-15 | 1 orë |

### Plani 30-ditor

- **Javë 1:** quick wins; F-03 (IP e klientit + kufi për llogari); F-12 (CI i gjelbër mbi gjithë kodin).
- **Javë 2:** F-04 (worker për expiry, reminders, mail, outbox); F-07 (ClamAV në staging, guard në prodhim); testet RBAC të plota (seksioni 6).
- **Javë 3:** CSP me nonce; F-11 (container scanning, Semgrep, pin imazhesh, deploy me miratim); ``pip-audit`/`npm audit` si hap i detyrueshëm në CI (tani pastër për prod), plus Trivy.
- **Javë 4:** F-13 (logim JSON, Sentry, alarme, `/ready`); provë restore e backup-it me matje RPO/RTO; F-17 (trigger për `receipts`); rishikim i politikës së retention dhe PII.

---

## 6. Teste dhe kontrolle CI për t'u shtuar

**Gjendja aktuale:** `tests/test_rbac.py` kontrollon vetëm tabelën rol→leje (`rbac.py`), jo rrugët reale. Teste RBAC në nivel endpoint ekzistojnë vetëm sporadikisht (`test_reservations.py:103`, `test_project_context.py`). Ka teste me thread-e për rezervime (`test_reservations.py:27`, `test_v8.py:416`).

1. **Test "çdo rrugë ka guard"** (rrugët nga `scripts/audit/route_matrix.py`): bie nëse një rrugë e re nuk ka `require(...)`, `CurrentSession`, `_customer`/`_staff`, dhe nuk është në një allowlist të shkruar me dorë (`/health`, `/public/*`, `/auth/login|register|verify-email|password/*`, `/auth/mfa/enroll|confirm`).
2. **Matricë rol × rrugë:** për secilin nga 9 rolet dhe çdo rrugë, ekzekuto kërkesën me payload minimal dhe verifiko që statusi ∈ {401,403,404} kur leja mungon, dhe se kurrë nuk është 2xx. Snapshot i lejeve pritura në git.
3. **IDOR:** Sales Agent A nuk lexon/ndryshon shitje, rezervim, klient, kontratë, dokument, shënim të Agent B (GET dhe mutim). Finance kundrejt projekteve jashtë `ProjectGrant`. Architect nuk lexon `ID_DOCUMENT`/kontrata. Customer A nuk lexon dokument/kërkesë të Customer B. ENGINEER/SITE_ARCHITECT në endpoint pa `project_scoped`.
4. **Viewer vetëm lexim:** çdo metodë ≠ GET kthen 403 për `VIEWER`.
5. **Double-sale/double-booking me kërkesa paralele:** N≥10 kërkesa HTTP të njëkohshme (jo vetëm thread-e mbi shërbimin) për `POST /reservations` dhe `POST /sales` mbi të njëjtën njësi; kërkohet saktësisht 1 sukses; njësia në një status të vetëm; një rresht aktiv.
6. **Idempotency e pagesave:** (a) i njëjti `idempotency_key` + payload i njëjtë, 10 herë paralel → 1 arkëtim, 1 rresht outbox; (b) i njëjti key + shumë tjetër → 409; (c) dy pagesa paralele me çelësa të ndryshëm që së bashku tejkalojnë borxhin → vetëm njëra kalon; (d) reversal i dyfishtë paralel → 1.
7. **Outbox/Alpha:** dërgim i përsëritur i të njëjtit rresht pas timeout-i *pasi* mock-u e ka ruajtur → asnjë dublikim; `ALPHA_MODE=live` refuzohet jashtë prodhimit; `alpha_write_enabled=false` bllokon shkrimin live.
8. **Sesione:** pas `logout`, pas ndryshimit të fjalëkalimit nga Admin, pas deaktivizimit, token i vjetër → 401. Kërkesë pas idle timeout → 401.
9. **Brute-force:** kovat e rate-limit janë të ndara për klientë me IP të ndryshme (pas F-03).
10. **Ngarkime:** SVG me `<script>`, `onload`, `xlink:href`, `<foreignObject>`, `url(...)`, DTD/XXE; PDF me `/JavaScript`; polyglot JPEG/PDF; zip bomb në XLSX/DOCX; emër skedari me `../`, Unicode RTL, CRLF; MIME i rremë.
11. **Header-a:** testi Playwright që verifikon CSP/HSTS/XFO në `/`, `/portal`, `/studio`.
12. **CI:** `semgrep --config p/fastapi --config p/nextjs`, `bandit`, `trivy image`, `pip-audit`, `npm audit --omit=dev`, `gitleaks` me `--redact`, `alembic upgrade head && alembic downgrade -1 && alembic upgrade head`, `alembic check`.

---

## 7. Çfarë nuk verifikohet nga kodi vetëm

| Çështje | Pse nuk verifikohet | Çfarë duhet |
|---|---|---|
| IP e klientit dhe proxy-ja e prodhimit (F-03) | Nuk ka konfigurim reverse proxy në repo | Diagram i rrjetit, konfigurim Caddy/Nginx/Cloudflare, test live me dy IP |
| TLS, HSTS, certifikata, versionet TLS | Varet nga hosti | Skanim me `testssl.sh`/SSL Labs mbi staging |
| Enkriptim at-rest për Postgres dhe S3 | Nuk konfigurohet në kod | Konfigurimi i diskut/KMS/SSE-S3 te ofruesi |
| Bucket privat në prodhim, versioning, lifecycle | `mc anonymous set none` vlen vetëm për MinIO dev | Politika e bucket-it, test anonim `GET` |
| Backup, retention, restore | Vetëm doc `consistent-backup.md` (provë fiktive, jo e prodhimit) | Plan backup i orarizuar, provë restore e matur me RPO/RTO |
| Mbrojtja e branch/tag, variablat e maskuara në GitLab | Cilësime në UI | Eksport i cilësimeve, listë anëtarësh me të drejta Maintainer |
| Pipeline-i real (a ekzekutohen SAST/dependency/secret) | Vetëm template-et janë të përfshira | Rezultatet e një pipeline-i të fundit |
| Skanimi i varësive | `pip-audit` dhe `npm audit` u ekzekutuan (shih G). Mbulimi i imazheve Docker dhe `osv-scanner` mungon | Trivy mbi imazhet; përsëritje periodike në CI |
| Historiku git për sekrete | U përdor regex mbi `git log -p`, jo `gitleaks` | `gitleaks detect --redact` (lokal, pa rrjet) |
| Rotullimi i çelësave (`JWT_SECRET`, `MFA_ENCRYPTION_KEY`, `MAIL_ENCRYPTION_KEY`, S3) | Nuk ka procedurë në repo | Runbook rotullimi; `MFA_ENCRYPTION_KEY` e humbur çaktivizon MFA për të gjithë |
| API e AlphaWeb | Skema, autentikimi, idempotency nga ana e tyre nuk janë të verifikuara; adapteri live është inert me qëllim | Dokumentim zyrtar, kompani testi, miratim i Finance. Provë se `find_document` mbështet kërkim me referencë |
| Njoftimi dhe përputhshmëria me ligjin për të dhëna personale | Jashtë kodit | Konsultim ligjor |

---

## 8. Zona shtesë që mungonin në kërkesë dhe duhen mbajtur parasysh

Këto nuk ishin në prompt-in origjinal. U trajtuan sipas mundësisë; ato që s'u kontrolluan janë shënuar.

| # | Zona | Pse ka rëndësi për Messaj Construction | Gjendja |
|---|---|---|---|
| K | **Sipërfaqja anonime** (faqja publike, `/public/*`, `POST /inquiries`, regjistrimi) | Pa autentikim, e hapur për spam, enumerim njësish, skrapim çmimesh. | Rate-limit ekziston (por shih F-03). Çmimet nuk ekspozohen si parazgjedhje. **Needs verification:** enumerimi i `/public/units/{id}` për njësi të pa-publikuara. |
| L | **Mass assignment / fusha të ndjeshme në PATCH** | `PATCH /customers/{id}` ndryshon çdo fushë të `CustomerIn` (`crm/router.py:273-282`). | Skema është e kufizuar; **needs verification** që `owner_id`, `company_id` s'janë në `CustomerIn`. |
| M | **Ndarje detyrash (4-eyes) për veprime financiare** | Admin ka të gjitha lejet; i njëjti person mund të regjistrojë dhe korrigjojë pagesë, ose të krijojë dhe miratojë zbritje. | Ka miratim për zbritje >5% dhe revokim, por jo detyrim që miratuesi të jetë person tjetër. Rekomandim: kontroll `approver != requester`. |
| N | **Siguria e emailit** | Header injection, phishing me lidhje reset, SPF/DKIM/DMARC të domenit. | Tokenat janë 256-bit, hash-uar, me skadim; lidhja ndërtohet nga `MAIL_PUBLIC_URL` (jo nga `Host` header, mirë). SPF/DKIM jashtë kodit. |
| O | **Privatësia dhe e drejta e fshirjes vs. audit append-only** | Ligji shqiptar për të dhëna personale kërkon minimizim, retention dhe të drejta të subjektit; audit-i i pandryshueshëm bie ndesh me fshirjen. | Nuk ka politikë retention/anonimizimi në kod. Rekomandim: pseudonimizim i PII në `audit_events.before/after`. (Referenca ligjore për t'u konfirmuar nga jurist.) |
| P | **Zinxhiri i furnizimit** | Imazhe bazë, paketa npm/PyPI, actions CI. | `uv.lock`/`package-lock.json` ekzistojnë; imazhet bazë jo me digest (përveç cloudflared). SBOM (`syft`/`cyclonedx`) mungon. |
| Q | **Menaxhimi i sekreteve dhe rotullimi** | Disa çelësa ndërvarësh (JWT, MFA, mail, S3, Alpha). | Vetëm validim për `JWT_SECRET`. Shih seksionin 7. |
| R | **CSRF dhe Server Actions** | Cookie `sameSite=lax` + Server Actions të Next kontrollojnë `Origin`; route handlers `POST` te `/api/onboarding/*` nuk kanë token CSRF. | Mbrojtja mbështetet te `sameSite=lax` (POST nga site tjetër nuk dërgon cookie). **Needs verification:** `serverActions.allowedOrigins` pas proxy-t; mbrojtje shtesë me kontroll `Origin` në handler-at POST. |
| S | **Rënie e shërbimit dhe abuzim burimesh** | Ngarkime deri 150 MB (video) lexohen në memorie (`file.file.read(limit+1)`), pa limit për kërkesa të njëkohshme. | Kufijtë për skedar ekzistojnë; nuk ka limit global/konkurrent. |
| T | **Mjedisi i zhvillimit/AI** | Skedarë të gjeneruar nga mjete AI hyjnë në repo (`CLAUDE.md`); `Messaj Construction*.txt` transkripte me përmbajtje klienti. | Mos vendos të dhëna reale klientësh në prompt/mjete të jashtme; shih F-12. |
| U | **Plani i incidentit** | Kush njoftohet, si revokohen sesionet masivisht, si izolohet Alpha. | Mungon runbook. Kill-switch ekziston pjesërisht: `ALPHA_MODE=disabled`, `session_version`. |

---

## Shtojcë — si të riprodhohet lista e rrugëve

```powershell
cd apps/api
$env:APP_ENV="test"; uv run --offline python ../../scripts/audit/route_matrix.py
```

Skripti importon aplikacionin dhe printon çdo rrugë me lejen e kërkuar (`+S` = `project_scoped`). Nuk hap lidhje me DB, S3 apo shërbime të jashtme. Mund të shërbejë si bazë për testin "çdo rrugë ka guard" (seksioni 6, pika 1).
