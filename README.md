# Messaj Construction

Platformë dygjuhëshe (shqip / anglisht) për menaxhimin e projekteve rezidenciale: nga projekti, ndërtesa, kati dhe apartamenti, te rezervimi, shitja, kontrata dhe arkëtimet. Përfshin ERP dhe CRM për stafin, faqe publike me zgjedhje interaktive të apartamentit mbi fasadë dhe planimetri, portal për klientin dhe studio për arkitektin.

*Detyrë kursi, Inxhinieri Softesh. Të gjitha të dhënat janë fiktive.*

> **English summary.** Bilingual (sq/en) ERP + CRM and public website for a construction and real-estate developer: projects → buildings → floors → units, interactive facade / floor-plan selection, reservations, sales, contracts, collections, customer portal, architectural studio, RBAC and a full audit trail. Stack: Next.js 16 + FastAPI + PostgreSQL + MinIO. Run it with `docker compose up -d --build` and open http://localhost:3410 (login `admin@messaj.demo` / `demo123`). All data is fictional demo data.

---

## Përmbajtja

1. [Çfarë bën platforma](#çfarë-bën-platforma)
2. [Si funksionon](#si-funksionon)
3. [Rolet](#rolet)
4. [Teknologjia](#teknologjia)
5. [Si ta ekzekutosh](#si-ta-ekzekutosh)
6. [Llogaritë demo](#llogaritë-demo)
7. [Të dhënat demo dhe ri-seed](#të-dhënat-demo-dhe-ri-seed)
8. [Testet dhe kontrollet](#testet-dhe-kontrollet)
9. [Struktura e projektit](#struktura-e-projektit)
10. [Dokumentacioni](#dokumentacioni)
11. [Statusi dhe kufizimet](#statusi-dhe-kufizimet)

---

## Çfarë bën platforma

**Faqja publike** (`/sq`, `/en`)
- Lista e ndërtesave dhe faqja e secilës, me galeri, hartë dhe të dhëna kryesore.
- **Eksploruesi i ndërtesës** (`/residences/<projekti>/explore`): fasada në ekran të plotë, me pamje Muzg / Ditë / Natë. Kur kalon miun mbi një kat ai ndriçohet, klikimi hap planimetrinë e katit dhe apartamentet e tij.
- Kërkimi dhe krahasimi i apartamenteve, faqja e secilit apartament, forma e kontaktit dhe e kërkesës për vizitë.
- Faqja publike nuk tregon statusin e apartamentit: çdo njësi shfaqet si "Pyet për disponueshmërinë".

**ERP / CRM për stafin** (pas hyrjes)
- **Projektet:** projekt → ndërtesa → hyrje → kate → njësi (apartament, parking, depo, lokal), me import nga Excel.
- **Inventari:** gjendja e çdo njësie mbi fasadë dhe planimetri me ngjyra sipas statusit.
- **CRM:** klientët, kërkesat nga faqja publike, aktivitetet, shënimet.
- **Rezervimet:** me afat, zgjatje me arsye dhe skadim automatik.
- **Shitjet dhe kontratat:** çmimi për m², zbritje me miratim, plani i pagesave (bankë, cash, e kombinuar, klering), kontrata nga shabllone DOCX dhe faqe e printueshme e kontratës.
- **Arkëtimet:** këstet, faturat, arkëtimet (të pandryshueshme), klering.
- **Raportet** dhe pasqyra për secilin rol.
- **AlphaWeb (kontabilitet):** integrim përmes adapterit dhe outbox transaksional. Në këtë version punon vetëm adapteri *mock*.
- **Auditi:** çdo ndryshim regjistrohet (kush, kur, para dhe pas), në tabelë që nuk mund të përditësohet ose fshihet.

**Studio e arkitektit**
- Ngarkimi i renderave, planimetrive dhe dokumenteve teknike.
- **Editori i poligoneve:** vizaton zona mbi fasadë (një për kat) dhe mbi planimetri (një për njësi) dhe i lidh me katet dhe njësitë.
- Rrjedha e publikimit: `DRAFT → PENDING_REVIEW → PUBLISHED`, me versione dhe rikthim.

**Portali i klientit** (`/portal`): regjistrim, pagesat, dokumentet e ndara dhe kërkesat e veta.

## Si funksionon

Cikli i shitjes së një apartamenti:

```
Klienti dërgon kërkesë  →  Agjenti e merr  →  Menaxheri e miraton
        →  Rezervim (njësia RESERVED, 7 ditë)
        →  Çmimi + plani i pagesave (zbritje >5% kërkon miratim)
        →  Shitje (DRAFT)  →  Kontrata e nënshkruar (CONTRACTED)
        →  Arkëtime  →  Paguar plotësisht (SOLD)
```

Statuset e njësisë: `AVAILABLE` (jeshile), `RESERVED` (portokalli), `CONTRACTED` (blu), `SOLD` (blu e errët), `BLOCKED` (gri).

Rregulla që sistemi i garanton:
- **Asnjë shitje e dyfishtë:** rezervimi dhe shitja kyçin njësinë (`SELECT … FOR UPDATE`) dhe baza e të dhënave ka indekse unikë të pjesshëm. Testohet me kërkesa paralele.
- **Leje në server:** çdo endpoint kontrollon lejen e rolit. Web-i vetëm fsheh atë që nuk lejohet, nuk jep akses.
- **Të dhënat financiare nuk fshihen:** përdoren statuset `CANCELLED`, `VOID`, `REVERSAL`.
- **Paratë** ruhen si `NUMERIC(14,2)` me monedhë, kurrë si float.
- **Tekstet e përkthyeshme** ruhen si JSON `{"sq": ..., "en": ...}`.

Hapat e plotë, secili me rolin që e bën: [docs/cikli-i-shitjes.md](docs/cikli-i-shitjes.md) dhe [docs/rolet-dhe-flow-et.md](docs/rolet-dhe-flow-et.md).

## Rolet

| Roli | Çfarë bën |
|---|---|
| `ADMIN` | Gjithçka, përfshirë përdoruesit dhe cilësimet |
| `SALES_MANAGER` | Miraton kërkesat dhe zbritjet, nënshkruan kontratat, publikon |
| `SALES_AGENT` | Merr kërkesat, rezervon, bën shitjen |
| `FINANCE` | Arkëtimet, këstet, dërgimi te Alpha |
| `ARCHITECT` | Studio: ngarkon, vizaton poligone, dërgon për publikim |
| `ENGINEER`, `SITE_ARCHITECT` | Vendim teknik mbi rishikimet, pranimi i dokumenteve të ndërtimit |
| `VIEWER` | Vetëm lexim |
| `CUSTOMER` | Portali i klientit (vetëm regjistrim publik) |

Matrica e plotë e lejeve: [docs/role-permissions.md](docs/role-permissions.md). Burimi i së vërtetës është [apps/api/app/core/rbac.py](apps/api/app/core/rbac.py).

## Teknologjia

| Pjesa | Teknologjia |
|---|---|
| `apps/web` | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, next-intl (sq/en), GSAP |
| `apps/api` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, uv |
| Ruajtja e skedarëve | S3 (MinIO lokalisht) |
| Testet | pytest, vitest, Playwright |
| Kontejnerët | Docker Compose |

## Si ta ekzekutosh

### Kërkesat
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (rruga më e thjeshtë)
- Vetëm për ekzekutim pa Docker: [uv](https://docs.astral.sh/uv/) dhe Node.js 22

### Mënyra 1: gjithçka me Docker (e rekomanduar)

```bash
cp .env.example .env              # në PowerShell: Copy-Item .env.example .env
docker compose up -d --build
```

Kjo ndez bazën e të dhënave, MinIO, API-n (që bën vetë migrimet dhe ngarkon të dhënat demo) dhe web-in. Pas 1–2 minutash:

| Shërbimi | Adresa |
|---|---|
| **Aplikacioni** | http://localhost:3410 |
| API (Swagger) | http://localhost:8410/docs |
| Konsola MinIO | http://localhost:9411 (`messaj` / `messaj-secret`) |
| Mailpit (opsionale) | `docker compose --profile mail up -d`, pastaj http://localhost:8025 |

Ndalimi: `docker compose down`. Për të fshirë edhe bazën e të dhënave: `docker compose down -v`.

### Mënyra 2: zhvillim me rifreskim të drejtpërdrejtë

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Ndryshimet në `apps/web` dhe `apps/api/app` zbatohen pa rindezur kontejnerët. Rindërtimi duhet vetëm kur ndryshojnë varësitë ose migrimet.

### Mënyra 3: API dhe web jashtë Docker

```bash
cp .env.example .env
cp .env.example apps/api/.env
docker compose up -d db minio minio-init     # vetëm infrastruktura

# API (terminali 1)
cd apps/api
uv run python -m alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload --port 8410

# Web (terminali 2)
cd apps/web
npm install
npm run dev -- -p 3410
```

Në Windows nuk ka `make`, ndaj përdor komandat e mësipërme. Në Linux/macOS mjafton `make infra migrate seed api` dhe `make web`.

## Llogaritë demo

Fjalëkalimi i të gjitha llogarive është **`demo123`**.

| Email | Roli |
|---|---|
| `admin@messaj.demo` | Administrator |
| `manager@messaj.demo` | Menaxher shitjesh |
| `agent@messaj.demo` | Agjent shitjesh |
| `finance@messaj.demo` | Financa |
| `architect@messaj.demo` | Arkitekt |
| `viewer@messaj.demo` | Shikues |
| `customer@messaj.demo` | Klient (portali `/portal`) |

Çfarë të provosh së pari:
1. Hyr si `admin@messaj.demo`, hap **Pasqyra** dhe **Inventari**.
2. Në faqen publike hap http://localhost:3410/sq/residences dhe zgjidh një ndërtesë, pastaj **Eksploro**: kalo miun mbi katet dhe kliko një.
3. Si `agent@`, krijo një rezervim dhe kthe-e në shitje. Si `manager@`, miratoje dhe gjenero kontratën.
4. Si `architect@`, hap **Studio** dhe shiko poligonet mbi fasadë.

## Të dhënat demo dhe ri-seed

Seed-i krijon një kompani fiktive, 3 projekte (Oborri Residence, Green Park, City Gardens, me kode `OBR`, `GPK`, `CTG`), njësi, klientë, shitje, rezervime, kontrata, planimetri ilustruese dhe përmbajtje për faqen kryesore. Imazhet e fasadave janë në [apps/api/app/staging_media/](apps/api/app/staging_media/).

Për të fshirë gjithçka dhe për ta ngarkuar nga e para (vetëm zhvillim/staging):

```bash
docker compose exec -e MESSAJ_RESET_CONFIRM=delete-demo-data api python -m app.seed --reset
```

Seed-i refuzon të ekzekutohet në `APP_ENV=production`.

## Testet dhe kontrollet

```bash
# API
cd apps/api
uv run ruff check . && uv run ruff format --check .
uv run mypy app
uv run pytest

# Web
cd apps/web
npm run lint && npm run typecheck && npm test
npm run test:e2e          # Playwright, kërkon API-n dhe web-in të ndezur
```

Testet e bazës së të dhënave rindërtojnë skemën, ndaj punojnë vetëm në një bazë të veçantë `messaj_test` dhe me `APP_ENV=test` (shih [apps/api/tests/conftest.py](apps/api/tests/conftest.py)). Pa PostgreSQL ato anashkalohen.

Migrim i ri: `cd apps/api && uv run alembic revision --autogenerate -m "..."`, pastaj kontrollo skedarin e krijuar.

## Struktura e projektit

```
apps/
  api/                 FastAPI
    app/core/          konfigurimi, db, RBAC, siguria, audit, storage, mail
    app/models/        modelet SQLAlchemy sipas fushës
    app/modules/       një dosje për fushë: catalog, sales, crm, collections,
                       design, documents, requests, portal, public, ...
    app/seed.py        të dhëna demo fiktive
    migrations/        Alembic
    tests/
  web/                 Next.js
    src/app/[locale]/  (app) ERP · (public) faqja publike · (immersive) eksploruesi
                       portal · login · register
    src/components/    ui, shell, explorer, studio, public
    messages/          përkthimet sq/en
    e2e/               testet Playwright
docs/                  arkitektura, rolet, cikli i shitjes, ADR, kërkesat
infra/                 init i PostgreSQL dhe i MinIO
docker-compose.yml     db, minio, api, web (+ mailpit si profil)
```

## Dokumentacioni

| Çfarë të gjesh | Ku |
|---|---|
| Arkitektura, modeli i të dhënave, makinat e gjendjes | [docs/architecture.md](docs/architecture.md) |
| Fjalori dhe proceset e biznesit | [docs/fjalor-dhe-procese-biznesi.md](docs/fjalor-dhe-procese-biznesi.md) |
| Cikli i shitjes hap pas hapi | [docs/cikli-i-shitjes.md](docs/cikli-i-shitjes.md) |
| Rolet dhe flukset | [docs/rolet-dhe-flow-et.md](docs/rolet-dhe-flow-et.md), [docs/role-permissions.md](docs/role-permissions.md) |
| Statusi i implementimit | [docs/implementation-status.md](docs/implementation-status.md), [docs/release-notes.md](docs/release-notes.md) |
| Vendimet e dizajnit | [docs/adr/](docs/adr/) |
| Kërkesat, backlog, user stories | [docs/requirements/](docs/requirements/), [docs/product-backlog.md](docs/product-backlog.md), [docs/user-stories.md](docs/user-stories.md) |
| Import projekti, formatet e skedarëve, kontratat | [docs/project-import-guide.md](docs/project-import-guide.md), [docs/architectural-file-formats.md](docs/architectural-file-formats.md), [docs/contract-template-guide.md](docs/contract-template-guide.md) |
| Udhëzime për agjentët AI dhe zhvilluesit e rinj | [CLAUDE.md](CLAUDE.md) |

## Statusi dhe kufizimet

- Projekt shkollor: të gjitha të dhënat janë **fiktive**. Mos vendos të dhëna reale klientësh në seed, teste ose staging.
- **AlphaWeb:** vetëm adapteri *mock* dhe outbox-i janë gati. API-ja reale nuk është verifikuar dhe shkrimi real është i fikur (`ALPHA_WRITE_ENABLED=false`).
- **Imazhet e fasadave dhe planimetritë** janë ilustruese (të shënuara si të tilla në faqe). Poligonet e kateve mbi fotot demo janë të përafërta, jo të vizatuara kat pas kati. Për saktësi, rivizatoji te Studio.
- **Shpërndarja:** [.gitlab-ci.yml](.gitlab-ci.yml) përshkruan një pipeline për GitLab, por hapat e deploy-it janë vetëm shembull. Nuk ka deploy në prodhim.
- Pjesë të specifikimit origjinal janë ende jashtë: shih listën në [docs/implementation-status.md](docs/implementation-status.md).
- Kredia e imazheve demo: [apps/api/app/staging_media/CREDITS.md](apps/api/app/staging_media/CREDITS.md).
