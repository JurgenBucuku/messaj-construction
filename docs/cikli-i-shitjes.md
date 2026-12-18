# Messaj Construction: cikli i shitjes së një apartamenti

> Nga kërkesa e klientit deri te pagesa e plotë: kush e bën çdo hap, çfarë statusi ka njësia (apartamenti, vendi i parkimit) dhe çfarë bllokohet në planimetri. Detajet teknike janë te [rolet-dhe-flow-et.md](rolet-dhe-flow-et.md) (F1–F3) dhe [architecture.md](architecture.md) §3.4 dhe §4.

## 1. Rolet në një shikim

| Roli | Çfarë bën në këtë cikël |
|---|---|
| **Klienti** | Dërgon kërkesën nga faqja publike ose portali. Më pas sheh pagesat dhe dokumentet e veta. |
| **Agjenti i shitjes** | Merr kërkesën, kontakton klientin, vendos çmimin dhe këstet, konverton rezervimin në shitje. |
| **Menaxheri i shitjeve** | Miraton kërkesën dhe zbritjet, zgjat ose liron rezervimin, gjeneron dhe nënshkruan kontratën. |
| **Financa** | Regjistron arkëtimet, ndjek këstet dhe dërgon dokumentet kontabël te Alpha. |
| **Arkitekti** | Nuk merr pjesë në këtë cikël. Vetëm mban planimetritë. |

## 2. Statuset e njësisë dhe ngjyrat në planimetri

| Statusi | Ngjyra në ERP | Kuptimi |
|---|---|---|
| `AVAILABLE` | jeshile | E lirë për t'u rezervuar ose shitur |
| `RESERVED` | portokalli | E rezervuar për një klient, e bllokuar për të tjerët |
| `CONTRACTED` | blu | Kontrata është nënshkruar, pagesat vazhdojnë |
| `SOLD` | blu e errët | Paguar plotësisht |
| `BLOCKED` | gri | Mbajtje nga menaxhmenti, pa klient |

**Faqja publike** nuk shfaq statuset: çdo njësi del "Pyet për disponueshmërinë". Klienti nuk e di nëse një apartament është i rezervuar.

## 3. Cikli hap pas hapi

| # | Hapi | Kush | Statusi i njësisë | Çfarë bllokohet ose kontrollohet | Dokumenti ose faturimi |
|---|---|---|---|---|---|
| 1 | Klienti dërgon kërkesë rezervimi | Klienti | `AVAILABLE` | Asgjë ende | Kërkesa `NEW` |
| 2 | Kërkesa shkon te agjenti (rutim ose radhë e përbashkët). Agjenti e merr dhe kontakton klientin | Agjenti | `AVAILABLE` | Asgjë | `ASSIGNED` → `IN_PROGRESS`, me shënime |
| 3 | Agjenti e dërgon për miratim | Agjenti | `AVAILABLE` | Asgjë | `PENDING_APPROVAL` |
| 4 | **Menaxheri e miraton kërkesën. Sistemi krijon rezervimin** | Menaxheri | **`RESERVED`** | **Plani i njësisë bllokohet:** askush tjetër nuk e rezervon ose e shet. Serveri e kontrollon nën kyçje dhe baza e të dhënave e garanton me indeks unik. Nëse e ka marrë dikush tjetër, kthehet gabimi `unit.not_available` (409) | Rezervimi `ACTIVE`, afat 7 ditë, audit |
| 5 | Agjenti vendos çmimin për m², mënyrën e shlyerjes (bankë, cash, e kombinuar, klering) dhe afatet e pagesave: për çdo afat shuma në bankë dhe në cash, me totalet e bankës, cash-it dhe totalin e përgjithshëm | Agjenti | `RESERVED` | Nëse zbritja kalon 5%, nuk mund të kalojë në shitje pa miratim | Kushtet e marrëveshjes |
| 6 | Miratimi i zbritjes mbi 5% | Menaxheri | `RESERVED` | `APPROVED` ose `REJECTED` | Audit |
| 7 | Zgjatja ose lirimi i rezervimit | Menaxheri, ose sistemi automatikisht | Kthehet `AVAILABLE` nëse lirohet ose skadon | Zgjatja ka arsye dhe maksimumi është 90 ditë. Paralajmërim 2 ditë para skadimit. Sistemi kontrollon skadimet çdo 15 minuta | Audit |
| 8 | Konvertimi në shitje (ose shitje direkte nga `AVAILABLE`) | Agjenti ose menaxheri | `RESERVED` | Vetëm rezervuesi mund ta kalojë në shitje | Shitja `DRAFT` |
| 9 | Gjenerimi i kontratës së premtimit | Menaxheri ose Financa | `RESERVED` | Para nënshkrimit mund të rigjenerohet dhe shitja mund të anulohet | Kontrata `ISSUED` |
| 10 | **Nënshkrimi i kontratës** | Menaxheri | **`CONTRACTED`** | Anulimi ose revokimi kërkon vendim të dytë (hapi 14) | **Fatura shtohet në outbox për Alpha**, plus Nr. Rep./Kol. dhe të dhënat noteriale |
| 11 | Arkëtimet kest pas kësti (cash ose bankë) | Financa | `CONTRACTED` | Sistemi rillogarit këstet (`PARTIAL`, `PAID`) dhe njofton afatet ose vonesat | Arkëtimi shkon te Alpha. Gabimi korrigjohet me anulim (`REVERSAL`), jo me fshirje |
| 12 | Pagesa e plotë | Sistemi | **`SOLD`** | Njësia mbyllet përfundimisht | Shitja `COMPLETED` |
| 13 | Kontrata finale | Menaxheri | `SOLD` | Premtimi bëhet `FINALIZED` | Kontrata finale ose shtojca |
| 14 | Revokimi i kontratës (rast i veçantë) | Menaxheri ose Financa e kërkon, një menaxher tjetër e miraton | Kthehet `AVAILABLE` pas lirimit | Kërkuesi nuk e miraton dot vetë. Lirimi i njësisë është hap më vete | Revokim me rimbursim, audit |
| 15 | Klienti sheh pagesat dhe dokumentet | Klienti | Pa ndryshim | Sheh vetëm të vetat dhe ato që i ndahen | Portali i klientit |

**Kodet e njësive:** apartamentet dhe njësitë e tjera mbajnë kodin e importit (p.sh. `Q2/K4A11`). Garsonieret kodifikohen `Q2/BK1A1`. Një kod ndryshohet vetëm nga faqja e strukturës së projektit, butoni **Kodi**, me arsye; ndryshimi regjistrohet në historik dhe dokumentet e lëshuara mbajnë kodin e vjetër.

## 4. Dy lloje bllokimi, mos i ngatërro

| | Rezervimi | `BLOCKED` |
|---|---|---|
| Për kë | Për një klient konkret | Pa klient, mbajtje e brendshme |
| Kush e bën | Menaxheri e miraton. Agjenti mund të rezervojë direkt nga Inventari | Vetëm menaxheri ose administratori |
| Afati | 7 ditë, zgjatet deri në 90 | Pa afat, deri sa ta heqë menaxheri |
| Si përfundon | Shitje, lirim ose skadim | Menaxheri e zhbllokon, me arsye |
| Kur lejohet | Vetëm nga `AVAILABLE` | Vetëm nga `AVAILABLE` |

## 5. Çfarë nuk mund të bëjë secili

| Roli | Nuk mund të |
|---|---|
| Agjenti | Zgjasë ose lirojë rezervime, miratojë zbritje, gjenerojë ose nënshkruajë kontrata, shohë ose regjistrojë pagesa, bllokojë njësi |
| Financa | Rezervojë, nënshkruajë kontrata |
| Arkitekti | Asgjë nga ky cikël (nuk sheh klientët, çmimet e negociuara, kontratat) |
| Të gjithë | Të shpërfillin serverin: çdo veprim kontrollohet te API, jo vetëm te butonat |

## 6. Siguria dhe gjurmimi

- **Pa shitje të dyfishtë:** dy persona që rezervojnë njësinë njëkohësisht, vetëm njëri ia del.
- **Audit:** çdo rezervim, lirim, bllokim, çmim dhe pagesë regjistrohet dhe nuk ndryshohet më.
- **Asgjë nuk fshihet:** pagesat dhe shitjet anulohen ose korrigjohen me shënime të reja, nuk fshihen.
