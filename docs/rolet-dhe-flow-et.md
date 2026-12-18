# Messaj Construction — Rolet dhe flow-et funksionale

> Çfarë bën secili rol në sistem, hap pas hapi, dhe si kalon puna nga një rol te tjetri. Termat shpjegohen në [fjalor-dhe-procese-biznesi.md](fjalor-dhe-procese-biznesi.md). Lejet vijnë nga `apps/api/app/core/rbac.py` dhe menutë nga `apps/web/src/lib/rbac.ts`. Përditësoje këtë dokument kur ndryshon një leje ose një flow.

**Si lexohet:**
- **Pjesa 1:** pamje e shpejtë e roleve dhe e menuve.
- **Pjesa 2:** kush fillon, kush miraton dhe kush vetëm lexon, për çdo proces.
- **Pjesa 3:** një seksion për çdo rol, me flow-et e tij dhe atë që **nuk** mund të bëjë.
- **Pjesa 4:** flow-et që kalojnë nëpër disa role, me diagrame.

Dy rregulla vlejnë për të gjitha rolet:
1. **Serveri vendos.** Menuja fsheh atë që nuk lejohet, por çdo veprim kontrollohet në API. Një buton që mungon nuk është mbrojtje, dhe një buton i dukshëm nuk është leje.
2. **Roli + projekti.** Roli tregon *çfarë* mund të bësh. Granti i projektit ose i njësisë tregon *ku*. Për stafin e kufizuar duhen të dyja. Admini është gjithmonë global.

---

## Pjesa 1 — Rolet me një shikim

| Roli | Kush është | Faqja e parë pas hyrjes | Menutë |
|---|---|---|---|
| **Administrator** (`ADMIN`) | Përgjegjësi i sistemit | Përmbledhja | Të gjitha, plus Alpha dhe Administrimi |
| **Menaxher shitjesh** (`SALES_MANAGER`) | Drejton shitjet dhe miraton përjashtimet | Përmbledhja | Përmbledhja, Projektet, Inventari, Kërkesat, Rezervimet, Shitjet, Kontratat, Kleringu, Klientët, Raportet, Studio, Ndryshimet, Website |
| **Agjent shitjesh** (`SALES_AGENT`), edhe i jashtëm | Punon me klientët dhe njësitë e tij | Përmbledhja | Përmbledhja, Projektet, Inventari, Kërkesat, Rezervimet, Shitjet, Kontratat, Klientët |
| **Financa** (`FINANCE`) | Arkëtimet, kontabiliteti, Alpha | Përmbledhja | Përmbledhja, Projektet, Inventari, Kërkesat, Shitjet, Kontratat, Arkëtimet, Kleringu, Klientët, Raportet, Alpha |
| **Arkitekt** (`ARCHITECT`) | Pronari i vizatimeve dhe i planimetrive | Studio | Studio, Përmbledhja, Projektet, Inventari, Kërkesat, Ndryshimet |
| **Inxhinier** (`ENGINEER`) | Jep vlerësim teknik për ndryshimet | Studio | Studio, Inventari, Ndryshimet |
| **Arkitekt zbatimi** (`SITE_ARCHITECT`) | Zbaton në kantier rishikimet e aprovuara | Studio | Studio, Inventari, Ndryshimet |
| **Shikues** (`VIEWER`) | Drejtues/aksioner që vetëm lexon | Përmbledhja | Përmbledhja, Projektet, Inventari, Kleringu, Raportet |
| **Klient** (`CUSTOMER`) | Blerësi ose blerësi i mundshëm | Portali | Portali i klientit dhe website-i |

---

## Pjesa 2 — Matrica: kush bën çfarë në çdo proces

**Shenjat:** **F** = fillon / kryen, **M** = miraton, **L** = vetëm lexon, — = nuk ka akses. Admini mund të bëjë gjithçka dhe nuk shfaqet në kolona.

| Procesi | Menaxher | Agjent | Financa | Arkitekt | Inxhinier | Ark. zbatimi | Shikues | Klient |
|---|---|---|---|---|---|---|---|---|
| Inventari: lexim | L | L | L | L | L | L | L | publik |
| Çmimi i listës, bllokimi i njësisë | F | — | — | — | — | — | — | — |
| Import inventari | F | L | L | L | L | L | L | — |
| Krijimi/ndryshimi manual i projektit, ndërtesave, hyrjeve, kateve dhe njësive; arkivimi | F | L | L | L | L | L | L | — |
| Historiku i ndryshimeve të projektit | L | — | — | — | — | — | — | — |
| Klientët (CRM) | F | F | L | — | — | — | — | vetë |
| Kërkesat e klientit | F + M (caktim, miratim) | F (të vetat dhe radha e përbashkët) | F (financiare) | F (ndryshime planimetrie) | — | — | — | F (dërgon) |
| Rezervimi | F | F | — | — | — | — | — | kërkon |
| Zbritja mbi 5% | **M** | kërkon | — | — | — | — | — | — |
| Zgjatja/lirimi i rezervimit | F | — | — | — | — | — | — | — |
| Shitja | F | F | L | — | — | — | — | — |
| Gjenerimi i kontratës | F | — | F | — | — | — | — | — |
| Nënshkrimi i kontratës | **F** | — | — | — | — | — | — | — |
| Nr. Rep./Kol. | F | — | F | — | — | — | — | — |
| Revokimi | F (kërkon) + **M** (person tjetër) | — | F (kërkon) | — | — | — | — | — |
| Arkëtimet dhe korrigjimet | L | — | **F** | — | — | — | — | L (të vetat) |
| Kleringu: krijim/miratim | F + **M** | — | L | — | — | — | L | — |
| Kleringu: shlyerje | — | — | **F** | — | — | — | — | — |
| Dokumentet: ngarkim | F | F | F | — | — | — | — | — |
| Dokumentet: ndarja me klientin | **F** | — | — | — | — | — | — | L (të ndarat) |
| Studio: ngarkim | F | — | — | F | — | — | — | — |
| Studio: poligonet, dërgimi për rishikim | — | — | — | **F** | — | — | — | — |
| Studio: publikimi | **M** | — | — | — | — | — | — | — |
| Studio: shikimi | L | — | — | L | L | L | — | — |
| Ndryshimet e planimetrisë: kërkesa | F | F | — | — | — | — | — | F (portal) |
| Ndryshimet e planimetrisë: shqyrtimi | L | — | — | **M** | rishikim teknik | L | — | — |
| Website CMS dhe publikimi i projektit | F | — | — | — | — | — | — | — |
| Raportet dhe dashboard-i | L | — | L | — | — | — | L | — |
| Alpha (outbox, rakordim) | — | — | F | — | — | — | — | — |
| Përdoruesit, grantet, auditi, shabllonet e kontratave | vetëm Admini | | | | | | | |

---

## Pjesa 3 — Flow-et sipas rolit

### 3.1 Agjenti i shitjes

**Qëllimi:** e çon klientin nga interesi deri te shitja. Punon vetëm me projektet ose njësitë që i janë caktuar, nëse është agjent i kufizuar ose i jashtëm.

**Flow A — Trajtimi i një kërkese**
1. Merr **njoftim** (zilja lart) për çdo kërkesë të re në radhën e përbashkët dhe për çdo kërkesë që i caktohet. Njoftimi e hap kërkesën direkt. Hap **Kërkesat** dhe sheh kërkesat e caktuara dhe radhën e përbashkët (`NEW`). Njoftimi për një kërkesë të re u shkon të gjithëve që mund ta hapin: Administratorit, Menaxherëve, Agjentëve kur kërkesa është në radhë, dhe Financës për pyetjet financiare.
2. **Merr** një kërkesë nga radha (`claim`) → `ASSIGNED`.
3. Kontakton klientin dhe e kalon kërkesën në `IN_PROGRESS`. Shton shënime.
4. Nëse është kërkesë **informacioni ose vizite**, e mbyll vetë (`CLOSED`).
5. Nëse është kërkesë **rezervimi**, e kalon në `PENDING_APPROVAL` → **kalon te Menaxheri** (shih F2).

**Flow B — Rezervimi**
1. Gjen klientin te **Klientët**, ose e krijon. Sistemi refuzon numrin e identifikimit të dyfishtë.
2. Te **Inventari** zgjedh një njësi `AVAILABLE` → **Rezervo**.
3. Vendos **çmimin e negociuar për m²**, **mënyrën e shlyerjes** (bankë, cash, e kombinuar, klering) dhe **planin e kësteve**. Sistemi llogarit vlerën dhe zbritjen.
4. Ruan → njësia bëhet `RESERVED`, me afat 7 ditë.
5. Nëse zbritja kalon 5%, rezervimi pret **miratimin e Menaxherit**. Agjenti nuk mund ta kthejë në shitje derisa të miratohet.
6. Nëse duhet ndryshuar marrëveshja, **rinegocion kushtet**, gjë që e rinis miratimin.

**Flow C — Shitja**
1. Te rezervimi i miratuar → **Konverto në shitje**. Kushtet dhe këstet kalojnë siç janë. Ose bën **shitje direkte** për një njësi `AVAILABLE`.
2. Shitja krijohet `DRAFT` → **kalon te Menaxheri ose Financa** për kontratën (F1).
3. Ngarkon dokumentet e klientit: ID, kontratën e skanuar, shtojcat.
4. Mund të hapë një **kërkesë për ndryshim planimetrie** për njësinë e klientit (F5).

**Nuk mund të:** zgjasë ose lirojë rezervime, miratojë zbritje, gjenerojë ose nënshkruajë kontrata, shohë ose regjistrojë pagesa, anulojë shitje, shohë raportet financiare, ose ndajë dokumente me klientin.

### 3.2 Menaxheri i shitjeve

**Qëllimi:** drejton shitjet, miraton përjashtimet tregtare dhe publikimin, dhe administron inventarin dhe website-in.

**Flow A — Radha dhe caktimi**
1. Sheh **të gjitha** kërkesat, ia cakton agjentëve dhe konfiguron **rutimin** sipas projektit dhe llojit.
2. **Miraton kërkesën për rezervim** → sistemi krijon rezervimin nën kyçje (F2).

**Flow B — Miratimet tregtare**
1. **Zbritjet:** sheh rezervimet `PENDING` dhe vendos `APPROVED` ose `REJECTED`.
2. **Zgjat** rezervimin (me arsye, deri në 90 ditë gjithsej) ose e **liron** (me arsye) → njësia kthehet `AVAILABLE`.
3. Merr paralajmërime 2 ditë para skadimit.

**Flow C — Kontratat**
1. Gjeneron **kontratën e premtimit** (ose atë finale direkt) nga shablloni aktiv → `ISSUED`.
2. Nëse duhen ndryshime para firmës, e rigjeneron. Versioni i vjetër bëhet `SUPERSEDED`.
3. **Nënshkruan** → shitja dhe njësia bëhen `CONTRACTED`, dhe fatura shtohet në outbox për Alpha.
4. Plotëson **Nr. Rep./Kol.** dhe të dhënat noteriale.
5. Më vonë gjeneron dhe nënshkruan **kontratën finale** (premtimi bëhet `FINALIZED`), ose **shtojca**.
6. **Anulon** një shitje vetëm para nënshkrimit, me arsye.

**Flow D — Revokimi** (shih F3)
- Mund ta **kërkojë** revokimin, ose ta **miratojë** kur e ka kërkuar dikush tjetër. Nuk mund të miratojë kërkesën e vet.
- Pas miratimit, **liron njësinë** si hap më vete.

**Flow E — Kleringu** (shih F4)
- Krijon marrëveshjen (njësitë bllokohen menjëherë), e dërgon për miratim, e miraton ose e refuzon, gjeneron kontratën e kleringut dhe e anulon nëse ende nuk ka shlyerje.

**Flow F — Inventari, onboarding dhe website**
1. **Import inventari:** ngarkon Excel-in → provë e thatë → **Zbato** ose **Anulo**.
1b. **Krijimi manual:** **Projektet → Projekt i ri** → **Struktura** → shton ndërtesat, hyrjet, katet dhe njësitë një nga një; i ndryshon (emra, emërtime, sipërfaqe, çmime) dhe i **arkivon** kur janë krijuar gabim. Rregullat janë të njëjtat si te importi. Njësitë e rezervuara, të kontraktuara, të shitura ose në klering nuk ndryshohen. Sheh **historikun** për projektin, katin dhe njësinë.
2. Ndryshon **çmimet e listës** dhe **bllokon/zhbllokon** njësi.
3. Ngarkon **asetet në masë**, rishikon sugjerimet e hartëzimit dhe kontrollon **gatishmërinë**.
4. **Studio:** miraton ose refuzon asetet që ka dërguar Arkitekti dhe rendit galerinë e publikuar (F6).
5. **Kopertina:** te faqja e projektit, karta *Galeria*, zgjedh **Vendos si kopertinë** për një foto të publikuar. Kopertina ndryshon njëkohësisht në ERP dhe në website.
6. **Website:** punon draft-in e faqes kryesore → parapamje → publikim. Për çdo projekt cakton publikimin, çmimet publike, hartën dhe SEO-në.

**Flow G — Dokumentet dhe raportet**
- Ngarkon dokumente, i **ndan me klientin**, i arkivon dhe sheh kush i ka hapur.
- Sheh dashboard-in dhe qendrën e raporteve, si dhe pagesat (pa i regjistruar).

**Nuk mund të:** regjistrojë ose korrigjojë arkëtime, shlyejë kleringe, vizatojë poligone ose dërgojë asete për rishikim, shqyrtojë ndryshime planimetrie, menaxhojë përdorues/grante/audit, ose ngarkojë shabllone kontratash.

### 3.3 Financa

**Qëllimi:** paratë dhe dokumentet kontabël: arkëtimet, korrigjimet, kleringu, Alpha dhe raportet financiare.

**Flow A — Arkëtimi**
1. Hap **Arkëtimet** dhe sheh këstet e hapura, në vonesë dhe në afat.
2. **Regjistron arkëtimin:** shitjen/këstin, shumën, `CASH` ose `BANK`, datën dhe referencën bankare. Sistemi kontrollon kufirin cash dhe nuk lejon tejkalimin e vlerës.
3. Sistemi rillogarit këstet (`PARTIAL`/`PAID`). Kur paguhet gjithçka, shitja bëhet `COMPLETED` dhe njësia `SOLD`.
4. Ngarkon **provën e pagesës**.
5. Arkëtimi shtohet automatikisht në outbox për Alpha.

**Flow B — Korrigjimi**
1. Arkëtim i gabuar → **Anulo** (`REVERSAL`) me arsye. Origjinali nuk preket.
2. Regjistron arkëtimin e saktë.

**Flow C — Këstet me klering dhe shlyerjet e kleringut**
1. Konfirmon një këst me klering si të kompensuar. Nuk krijohet arkëtim.
2. Te **Kleringu** regjistron **kompensimet** (punime ose materiale të verifikuara) dhe **pagesat e diferencës**. Marrëveshja kalon `PARTIALLY_SETTLED` → `FULLY_SETTLED`. Korrigjimet bëhen me `REVERSAL`.

**Flow D — Kontratat**
- Gjeneron kontrata (por nuk i nënshkruan), plotëson **Nr. Rep./Kol.** dhe mund të **kërkojë revokim**. Miratimin e revokimit e bën Menaxheri.

**Flow E — Alpha**
1. Hap **Alpha** dhe sheh outbox-in: çfarë është dërguar, konfirmuar, dështuar ose kërkon rishikim.
2. Rastet `DEAD` ose `NEEDS_REVIEW` i verifikon dhe i **riprovon me dorë** kur janë provuar të munguara.
3. Lidh klientët me kodin e tyre në Alpha dhe bën **rakordimin** e bilanceve (vetëm lexim).

**Flow F — Kërkesat dhe raportet**
- Trajton kërkesat **financiare** të klientëve.
- Sheh dashboard-in, parashikimin mujor të arkëtimeve (bankë/cash), vonesat dhe pasqyrat e klientëve, dhe i eksporton.

**Nuk mund të:** krijojë rezervime ose shitje, nënshkruajë kontrata, miratojë revokime ose zbritje, krijojë/miratojë kleringe, ndryshojë çmime, ose ndajë dokumente me klientin.

### 3.4 Arkitekti

**Qëllimi:** pronari i vizatimeve, planimetrive dhe gjeometrisë, dhe shqyrtuesi i ndryshimeve të brendshme. **Nuk** sheh klientët, çmimet e negociuara, kontratat ose Alpha-n.

**Flow A — Publikimi i planimetrive** (shih F6)
1. Te **Studio** ngarkon fasadën, planimetritë e kateve dhe të njësive, renderat, videot dhe CAD-in → `DRAFT`.
2. Vizaton **poligonet**: katet në fasadë, njësitë në planimetri. I lidh dhe, kur del version i ri, trashëgon gjeometrinë.
3. Plotëson metadatat dhe renditjen në draft.
4. **Dërgon për rishikim** → `PENDING_REVIEW` → **kalon te Menaxheri**.
5. Nëse refuzohet, e korrigjon dhe e ridërgon. Nëse miratohet, publikohet dhe versioni i vjetër bëhet `SUPERSEDED`.
6. Arkivon draft-et që nuk duhen më.
7. Për të **redaktuar** një fasadë ose planimetri të publikuar: zgjedh versionin dhe klikon **Krijo version të ri (redakto)**. Objekti, lloji, hyrja, kati dhe njësia plotësohen vetë; pastaj trashëgon poligonet nëse përmasat janë të njëjta.

**Flow B — Ndryshimet e planimetrisë** (shih F5)
1. Merr kërkesat `DESIGN_CHANGE` te **Kërkesat** dhe kërkesat e brendshme te **Ndryshimet**.
2. `OPEN` → **IN_REVIEW**: shqyrton dhe komenton, dhe merr vlerësimin e Inxhinierit.
3. Vendos **APPROVED** ose **REJECTED**. Pas zbatimit e shënon **DONE**.
4. Planimetrinë e re e ngarkon si version të ri të asetit (Flow A).

**Nuk mund të:** publikojë vetë asetet, shohë emrat e klientëve ose çmimet e marrëveshjeve, prekë rezervime, shitje, pagesa dhe dokumente klientësh, ose krijojë/ndryshojë projekte, kate dhe njësi (këtë e bën Menaxheri; Arkitekti punon mbi katet dhe njësitë që ekzistojnë).

### 3.5 Inxhinieri

**Qëllimi:** vlerëson teknikisht ndryshimet. Sheh **vetëm projektet ose njësitë që i janë caktuar**.

1. Hap **Studio** dhe **Ndryshimet** dhe sheh skedarët teknikë dhe kërkesat e projekteve të tij.
2. Për çdo ndryshim jep **rishikimin teknik** (`technical:review`) dhe komente.
3. Arkitekti merr vendimin përfundimtar.

**Nuk mund të:** ngarkojë ose publikojë asete, shohë të dhëna tregtare, financiare, ligjore ose të Alpha-s. *Rrjedha formale inxhinierike është ende e pjesshme.*

### 3.6 Arkitekti i zbatimit

**Qëllimi:** zbaton në kantier atë që është aprovuar. Sheh **vetëm projektet ose njësitë e caktuara**.

1. Hap **Studio** dhe **Ndryshimet** dhe sheh skedarët teknikë të aprovuar dhe informacionin e ndryshimeve (`construction:read`).
2. Identifikon njësitë që ndryshojnë nga projekti fillestar dhe zbaton rishikimin e fundit.

**Nuk mund të:** ndryshojë asgjë, ose shohë të dhëna tregtare/financiare.

### 3.7 Shikuesi

**Qëllimi:** monitorim pa ndryshime.

1. **Përmbledhja:** dashboard-i ekzekutiv sipas projektit dhe total.
2. **Projektet** dhe **Inventari:** gjendja e njësive, pa emra klientësh dhe pa çmime të negociuara.
3. **Kleringu:** lexim.
4. **Raportet:** raportet e lejuara dhe eksporti i tyre.

**Nuk mund të:** shohë shënime personale, dokumente ose të dhëna të klientëve, apo bëjë ndonjë veprim.

### 3.8 Klienti

**Qëllimi:** sheh pronat e veta dhe komunikon me Messaj-n.

1. **Website:** shfleton projektet dhe njësitë. Statusi është neutral dhe çmimet shfaqen sipas cilësimit. Mund të dërgojë formë kontakti ose vizite pa llogari.
2. **Regjistrimi:** krijon llogari → verifikon email-in. Llogaria është gjithmonë `CUSTOMER`.
3. **Portali:**
   - pasqyra: pronat, kontratat, këstet, pagesat dhe bilanci;
   - **dokumentet** që i janë ndarë shprehimisht, për shkarkim;
   - **kërkesat**: rezervim, informacion, vizitë, ndryshim planimetrie, financiare, dokument, mbështetje. Mund t'i ndjekë dhe t'i tërheqë (`CANCELLED`);
   - **të preferuarat** dhe **njoftimet**.
4. Një kërkesë rezervimi **nuk** e rezervon njësinë. Rezervimi ndodh vetëm pas miratimit nga Menaxheri.

**Nuk mund të:** shohë të dhëna të klientëve të tjerë, dokumente të pandara ose shënime të brendshme.

### 3.9 Administratori

**Qëllimi:** ka çdo leje, dhe ka përgjegjësinë e konfigurimit dhe të kontrollit.

1. **Përdoruesit:** krijon llogari, cakton rolin, çaktivizon dhe rivendos MFA-në.
2. **Grantet:** cakton projektet ose njësitë për stafin e kufizuar (agjentë të jashtëm, inxhinierë, arkitektë zbatimi). Llogaria e re e kufizuar nuk sheh asgjë pa grant.
3. **Shabllonet e kontratave:** ngarkon DOCX-in, e validon dhe e **aktivizon**.
4. **Auditi:** kontrollon kush bëri çfarë, kur dhe pse.
5. **Alpha dhe cilësimet:** outbox-i, mënyra e integrimit, cilësimet e sistemit.
6. Kur duhet, mund të kryejë çdo flow të roleve të tjera. Korrigjimet mbeten të audituara dhe asgjë financiare nuk fshihet.

---

## Pjesa 4 — Flow-et ndër-role

### F1. Nga kërkesa te pagesa e plotë

```mermaid
sequenceDiagram
    actor K as Klienti
    participant A as Agjenti
    participant M as Menaxheri
    participant F as Financa
    participant S as Sistemi
    K->>S: Kërkesë rezervimi (portal/website)
    S->>A: NEW → rutim / radha e përbashkët
    A->>S: Merr kërkesën, kontakton klientin
    A->>M: PENDING_APPROVAL
    M->>S: Miraton kërkesën
    S->>S: Krijon rezervimin (njësia RESERVED)
    A->>S: Vendos çmimin/m², mënyrën e shlyerjes, këstet
    alt Zbritja > 5%
        S->>M: Miratim zbritjeje
        M->>S: APPROVED
    end
    A->>S: Konverto në shitje (DRAFT)
    M->>S: Gjeneron premtimin → nënshkruan
    S->>S: Shitja + njësia CONTRACTED, faturë në outbox
    M->>S: Nr. Rep./Kol.
    loop Për çdo këst
        S->>F: Njoftim afati / vonese
        F->>S: Regjistron arkëtimin (cash/bankë)
        S->>S: Rillogarit këstet, arkëtim në outbox
    end
    S->>S: Pagesa e plotë → shitja COMPLETED, njësia SOLD
    M->>S: Kontrata finale → premtimi FINALIZED
    K->>S: Sheh pagesat dhe dokumentet në portal
```

### F2. Rezervimi me zbritje dhe afat

```
Agjenti: rezervon me çmim/m²  ──▶  zbritja ≤ 5%? ── po ──▶ gati për shitje
                                          │ jo
                                          ▼
                              Menaxheri: APPROVED / REJECTED
                                          │
          ┌───────────────────────────────┼─────────────────────────────┐
  2 ditë para skadimit:            Menaxheri: zgjat           Sistemi: skadon automatikisht
  njoftim për përgjegjësin         (me arsye, ≤ 90 ditë)      (EXPIRED, njësia AVAILABLE)
                                   ose liron (me arsye)
```

### F3. Revokimi i kontratës (dy persona)

```mermaid
sequenceDiagram
    participant R as Kërkuesi (Menaxher ose Financa)
    participant P as Aprovuesi (Menaxher tjetër)
    participant S as Sistemi
    R->>S: Kërkon revokim (arsye, shuma e rimbursimit)
    S->>S: Krijon REVOCATION: PENDING_APPROVAL
    P->>S: Hap rishikimin financiar (paguar, mbetur, dokumente Alpha)
    alt Miratohet
        P->>S: Miraton
        S->>S: Shitja REVOKED, këstet CANCELLED, arkëtimet mbeten
        Note over S: Njësia mbetet e zënë
        P->>S: Liron njësinë (konfirmon rimbursimet nëse ka pagesa)
        S->>S: Njësia AVAILABLE (e audituar)
    else Refuzohet
        P->>S: Refuzon me shënim
    end
```

### F4. Kleringu

```
Menaxheri: krijon marrëveshjen (njësi + zëra)  → DRAFT, njësitë CLEARING
Menaxheri: dërgon për miratim                  → PENDING_APPROVAL
Menaxheri/Admini: miraton                      → ACTIVE
Menaxheri: gjeneron kontratën e kleringut      → nënshkrim
Financa: kompensime + pagesa diference         → PARTIALLY_SETTLED → FULLY_SETTLED
(Anulim nga Menaxheri vetëm pa shlyerje        → CANCELLED, njësitë AVAILABLE)
Shikuesi / Financa: e ndjekin në raport
```

### F5. Ndryshimi i planimetrisë

```mermaid
sequenceDiagram
    actor K as Klienti
    participant A as Agjenti / Menaxheri
    participant AR as Arkitekti
    participant I as Inxhinieri
    participant M as Menaxheri
    participant AZ as Arkitekti i zbatimit
    K->>AR: Kërkesë DESIGN_CHANGE (portal)
    A->>AR: ose kërkesë e brendshme (OPEN)
    AR->>AR: IN_REVIEW, shqyrton dhe komenton
    AR->>I: Kërkon vlerësim teknik
    I->>AR: Rishikim teknik dhe komente
    AR->>AR: APPROVED / REJECTED
    AR->>M: Ngarkon planimetrinë e re → PENDING_REVIEW
    M->>M: Miraton publikimin (versioni i vjetër SUPERSEDED)
    AZ->>AZ: Lexon rishikimin e aprovuar, zbaton
    AR->>AR: DONE
```

### F6. Publikimi i një aseti arkitekturor

```
Arkitekti:  ngarko → vizato/lidh poligonet → dërgo për rishikim   (DRAFT → PENDING_REVIEW)
Menaxheri:  miraton → PUBLISHED  (versioni i mëparshëm mbetet live deri tani, pastaj SUPERSEDED)
            ose refuzon → REJECTED → Arkitekti korrigjon dhe ridërgon
Redaktimi:  një aset i publikuar nuk ndryshohet; "Krijo version të ri (redakto)" ngarkon v+1 për të
            njëjtin objekt/kat/njësi → "Trashëgo poligonet e publikuara" (nëse përmasat janë të njëjta)
            → rregullo → ruaj → dërgo për rishikim
Rezultati:  plani shfaqet në inventarin e ERP-së, në PDF dhe në website (status neutral)
```

### F7. Dokumenti i klientit

```
Agjenti/Menaxheri/Financa: ngarkon (sipas llojit)  → QUARANTINE → skanim → AVAILABLE ose REJECTED
Menaxheri: "Ndaje me klientin"                     → klienti e sheh në portal
Klienti: shkarkon                                  → regjistrohet në historikun e aksesit
Menaxheri: arkivon ose zëvendëson me version të ri
```

### F8. Ngritja e një projekti të ri

```
Admini:     krijon përdoruesit dhe grantet për projektin; aktivizon shabllonin e kontratës
Menaxheri:  importon inventarin (provë e thatë → zbato) OSE e krijon manualisht:
            Projekt i ri (draft) → Struktura → ndërtesa → hyrje/kate → njësi; vendos çmimet
            (projects:write për projektin/ndërtesat/katet, units:write për njësitë)
Arkitekti:  ngarkon dhe hartëzon fasadat dhe planimetritë (edhe për katet dhe njësitë e krijuara
            manualisht; lidhja "Planimetria" e katit hap editorin) → dërgon për rishikim
Menaxheri:  publikon asetet; kontrollon gatishmërinë; publikon projektin në website
Agjentët:   fillojnë rezervimet
```
