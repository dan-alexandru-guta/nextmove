# NextMove – sistem de recomandare pentru boardgames

NextMove este o aplicație web în Flask care recomandă boardgames potrivite gusturilor utilizatorului și contextului în care joacă: numărul de jucători, timpul disponibil și complexitatea dorită. Recomandările combină similaritatea de conținut dintre jocuri, filtrarea colaborativă din [Recombee](https://www.recombee.com/) și popularitatea boardgames.

Proiect realizat la disciplina **Sisteme de Recomandare** de GUȚĂ Dan-Alexandru și DOBRINOIU David.

## Funcționalități

- Recomandări personalizate pe pagina principală, cu explicația fiecărei recomandări („Seamănă cu Pandemic”, „Apreciat de jucători cu gusturi asemănătoare”).
- Filtru de context: număr de jucători, durată maximă și complexitate maximă, care se poate salva ca preferință.
- Pagina fiecărui joc, cu rating de 1–5 stele, wishlist și două liste de jocuri similare: după mecanici (conținut) și după ce au mai jucat alți utilizatori (colaborativ).
- Cont nou cu un quiz scurt pentru cold start, inclusiv o variantă pentru cei care nu cunosc boardgames.
- Pagina de profil, care arată modelul utilizatorului și istoricul interacțiunilor.
- Catalog cu căutare după nume.

## Tehnologii

Python 3, Flask, pandas, NumPy, [Recombee Python SDK](https://github.com/recombee/python-api-client), python-dotenv.

## Cum funcționează recomandarea

NextMove este un sistem **hibrid**. Fiecare joc candidat primește un scor:

```
scor(joc) = α · conținut + β · colaborativ + γ · popularitate
```

| Componentă | Cum se calculează | Unde |
| --- | --- | --- |
| Conținut | similaritatea cosinus dintre profilul utilizatorului și vectorul jocului (mecanici și domenii ponderate IDF, plus complexitatea), înmulțită cu un factor de calitate | `recommender.py`, local |
| Colaborativ | poziția jocului în recomandările Recombee (scenariul `homepage-hybrid`, logica `recombee:personal`) | Recombee |
| Popularitate | media bayesiană a rating-ului din dataset | `catalog.py` |

Ponderile depind de numărul de jocuri distincte cu care a interacționat utilizatorul (k). Un utilizator fără istoric primește doar jocuri populare, iar pe măsură ce interacționează crește ponderea filtrării colaborative:

| k | α (conținut) | β (colaborativ) | γ (popularitate) |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 1 |
| 3 | 0.57 | 0.10 | 0.33 |
| 10 | 0.52 | 0.33 | 0.15 |
| 20+ | 0.30 | 0.60 | 0.10 |

Pașii calculului:

```
istoric   = vizualizari + ratinguri + wishlist ale utilizatorului (din Recombee)
profil    = suma( pondere_interactiune * vector(joc) ) pentru jocurile din istoric
candidati = jocurile care respecta contextul (jucatori, durata, complexitate) si nu sunt in istoric
continut  = cos(profil, vector(joc)) * (0.5 + 0.5 * popularitate)
colab     = 1 - pozitie / 50   pentru primele 50 de jocuri recomandate de Recombee
scor      = α*continut + β*colab + γ*popularitate
top 10    = cele mai mari scoruri, cel mult un joc din aceeasi serie (ex. "Pandemic: ...")
            + un loc pentru un joc din long tail (sub 500 de voturi), daca lista nu are deja unul
```

Ponderea unei interacțiuni în profil: vizualizare 0,3; wishlist 0,8; rating de 1–5 stele transformat în intervalul [-1, 1] (1 stea = -1, 3 stele = 0, 5 stele = 1).
Dacă Recombee nu răspunde, partea colaborativă e înlocuită de conținut și aplicația continuă să funcționeze.

### Cold start

- **Utilizator nou:** completează un quiz cu 4 întrebări: câți jucători, cât timp, ce complexitate și 3 jocuri cunoscute. Cele 3 jocuri devin primele ratinguri (4 stele), iar răspunsurile devin contextul implicit.
- **Utilizator care nu cunoaște boardgames:** bifează „Sunt nou în boardgames”, nu alege niciun joc, iar complexitatea maximă e limitată la 2. Recomandările vin doar din popularitate: jocuri ușor de învățat și bine cotate.
- **Joc nou:** are mecanici, domenii și complexitate din prima clipă, deci apare imediat în recomandările de conținut și la „Asemănătoare ca mecanici”.

### Long tail

În catalog, 79% dintre jocuri au sub 500 de voturi, dar strâng doar 12% din voturi. Ca să nu fie recomandate mereu aceleași titluri cunoscute:

- un loc din top 10 este rezervat celui mai bun joc cu sub 500 de voturi, cu eticheta „Descoperire”;
- similaritatea de conținut nu ține cont de numărul de voturi, iar ponderea IDF favorizează mecanicile rare;
- factorul de calitate (0,5 + 0,5 · popularitate) nu lasă jocurile obscure și slab cotate să domine lista;
- media bayesiană `(v · R + m · C) / (v + m)`, cu m = 200, trage spre media generală ratingul jocurilor cu puține voturi.

### Scenarii Recombee

Scenariile se creează o singură dată din Recombee Admin UI → Scenarios, cu tipul **Ranked List**. Logica, filtrul și booster-ul le trimite aplicația la fiecare cerere (`scenarios.py`).

| Scenariu | Endpoint | Logică | Folosit pentru |
| --- | --- | --- | --- |
| `homepage-hybrid` | Recommend Items to User | `recombee:personal`, filtrul de context și booster pe popularitate | partea colaborativă a listei „Alese pentru tine” |
| `similar-games` | Recommend Items to Item | `recombee:similar` | „Jucătorii care l-au apreciat au mai jucat”, pe pagina jocului |

## Dataset

[Board Games (Kaggle)](https://www.kaggle.com/datasets/melissamonfared/board-games) conține date despre boardgames colectate de pe [BoardGameGeek (BGG)](https://boardgamegeek.com/) în februarie 2021: un rând pentru fiecare joc, 20.343 de jocuri și 14 coloane. Sunt incluse doar jocurile care apar în clasamentul BGG, adică au cel puțin 30 de voturi. Sursa originală este Dilini Samarasinghe, *BoardGameGeek Dataset on Board Games*, IEEE Dataport, 2021, [doi:10.21227/9g61-bs59](https://dx.doi.org/10.21227/9g61-bs59).

### Coloanele datasetului

| Coloană | Descriere | Exemplu (Pandemic) |
| --- | --- | --- |
| `ID` | ID-ul jocului pe BoardGameGeek | 30549 |
| `Name` | Numele jocului | Pandemic |
| `Year Published` | Anul în care a fost publicat jocul | 2008 |
| `Min Players` | Numărul minim de jucători recomandat de creatorii jocului | 2 |
| `Max Players` | Numărul maxim de jucători recomandat de creatorii jocului | 4 |
| `Play Time` | Durata medie a unei partide, sugerată de creatori, în minute | 45 |
| `Min Age` | Vârsta minimă recomandată a jucătorilor | 8 |
| `Users Rated` | Numărul de utilizatori care au dat un rating jocului | 102214 |
| `Rating Average` | Ratingul mediu al jocului, pe o scară de la 1 la 10 | 7.61 |
| `BGG Rank` | Poziția jocului în clasamentul BoardGameGeek | 99 |
| `Complexity Average` | Complexitatea medie a jocului, pe o scară de la 1 la 5 | 2.41 |
| `Owned Users` | Numărul de utilizatori BGG înregistrați care dețin jocul | 155312 |
| `Mechanics` | Mecanicile de joc folosite (listă separată prin virgulă) | Action Points, Cooperative Game, Hand Management, ... |
| `Domains` | Domeniile din care face parte jocul (Strategy, Family, Party etc.) | Family Games, Strategy Games |

### Reducerea la 15.000 de jocuri

Baza de date Recombee folosită permite 15.000 de item-uri (`ITEM_LIMIT` în `config.py`). `reduce_dataset.py`:

1. elimină rândurile fără ID sau fără nume și ID-urile duplicate (rămân 20.327 de jocuri);
2. păstrează mereu 22 de jocuri cunoscute (Pandemic, Wingspan, Azul, Catan, Codenames etc.);
3. șterge aleator restul, cu seed fix (42), până rămân 15.000 de jocuri;
4. salvează rezultatul în `data/games.csv`, în UTF-8 (fișierul original este în Latin-1).

### Cazuri particulare din date

| Caz | Jocuri (din 15.000) | Cum e tratat |
| --- | --- | --- |
| Fără `Domains` | 7.455 (50%) | vectorul de conținut folosește doar mecanicile și complexitatea |
| Fără `Mechanics` | 1.172 | se bazează pe domenii, complexitate și popularitate |
| `Play Time` = 0 | 400 | excluse când se filtrează după durată |
| An 0 sau negativ (jocuri antice sau fără an) | 148 | afișat ca atare, nu intră în calcul |
| Mai multe ediții din aceeași serie (Monopoly are 88) | 2.460, în 806 serii | cel mult un joc din aceeași serie în top 10 |

### Proprietățile jocurilor în Recombee

`upload_catalog.py` urcă fiecare joc ca item, cu ID-ul BGG ca `itemId` și următoarele proprietăți:

| Proprietate | Tip | Din coloana | Ce reprezintă |
| --- | --- | --- | --- |
| `name` | string | `Name` | numele jocului, afișat în aplicație |
| `year` | int | `Year Published` | anul publicării |
| `min_players` | int | `Min Players` | numărul minim de jucători; folosit de filtrul de context |
| `max_players` | int | `Max Players` | numărul maxim de jucători; folosit de filtrul de context |
| `play_time` | int | `Play Time` | durata unei partide în minute; folosită de filtrul de context |
| `min_age` | int | `Min Age` | vârsta minimă recomandată |
| `users_rated` | int | `Users Rated` | câte voturi are jocul; decide dacă jocul e în long tail |
| `rating` | double | `Rating Average` | ratingul mediu BGG (1–10) |
| `complexity` | double | `Complexity Average` | complexitatea (1–5); intră în vectorul de conținut și în filtrul de context |
| `mechanics` | set | `Mechanics` | mecanicile de joc; baza similarității de conținut |
| `domains` | set | `Domains` | domeniile, fără sufixul „Games” (ex. `Strategy`, `Family`) |
| `popularity` | double | calculată | media bayesiană a ratingului; folosită pentru cold start și de booster-ul scenariului `homepage-hybrid` |

[Link Database Recombee](https://admin.recombee.com/databases/unstb-gutadanalexandru/)

## Modelul utilizatorului

Aplicația nu are o bază de date proprie: profilul și istoricul fiecărui utilizator stau în Recombee și sunt citite la fiecare recomandare.

| Proprietate utilizator | Tip | Ce reprezintă |
| --- | --- | --- |
| `username` | string | numele afișat; aleatoriu pentru utilizatorii generați (ex. `SneakyMeeple42`) |
| `taste_profile` | string | profilul de gust: cooperativ, party, strategie, familie, wargame, deck-building, abstract; `nou` sau `incepator` pentru conturile create în aplicație |
| `preferred_players` | int | numărul obișnuit de jucători; contextul implicit |
| `max_play_time` | int | durata maximă dorită, în minute; contextul implicit |
| `max_complexity` | double | complexitatea maximă dorită (1–5); contextul implicit |
| `synthetic` | boolean | `true` pentru utilizatorii generați de `generate_users.py` |

| Interacțiune | Request Recombee | Când se trimite |
| --- | --- | --- |
| Vizualizare | `AddDetailView` | la deschiderea paginii unui joc |
| Rating | `AddRating` (valoare în [-1, 1]) | la notarea cu 1–5 stele și pentru cele 3 jocuri din quiz |
| Wishlist | `AddBookmark` | la apăsarea butonului „+ Wishlist” |

`generate_users.py` creează 50 de utilizatori, fiecare cu un profil de gust și 15–30 de vizualizări: 80% din jocuri care se potrivesc profilului, 20% aleatoare. Cam jumătate din jocurile văzute primesc și un rating. Scriptul creează și utilizatorul `demo_user`, care a văzut 3 jocuri cooperative.

## Structura proiectului

```
nextmove/
├── app.py               aplicația Flask: rute, sesiune, interacțiuni
├── recommender.py       sistemul hibrid, interacțiunile și utilizatorii
├── catalog.py           citește data/games.csv, construiește vectorii de conținut și popularitatea
├── scenarios.py         scenariile Recombee și filtrul ReQL de context
├── config.py            citește datele din .env și creează clientul Recombee
├── reduce_dataset.py    pasul 1: reduce datasetul la 15.000 de jocuri
├── upload_catalog.py    pasul 2: proprietățile și jocurile în Recombee
├── generate_users.py    pasul 3: utilizatori generați și interacțiuni
├── data/
│   ├── BGG_Data_Set.csv datasetul original (20.343 de jocuri)
│   └── games.csv        datasetul redus (15.000 de jocuri)
├── templates/           paginile HTML (Jinja)
├── static/style.css     stilul interfeței
├── requirements.txt
├── .env.example         modelul pentru fișierul .env
└── .gitignore
```

## Instalare și rulare

1. Clonați repository-ul și instalați dependențele:

   ```bash
   git clone <linkul-repository-ului>
   cd nextmove
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Linux / macOS
   pip install -r requirements.txt
   ```

2. Creați fișierul `.env` pornind de la `.env.example` și completați datele bazei de date Recombee (Admin UI → Settings → API ID & Tokens):

   ```
   RECOMBEE_DB_ID=numele-bazei-de-date
   RECOMBEE_PRIVATE_TOKEN=tokenul-privat
   RECOMBEE_REGION=eu-west
   FLASK_SECRET_KEY=un-sir-lung-si-aleatoriu
   ```

   Se folosește tokenul **privat**. Regiunea poate fi `eu-west`, `us-west`, `ap-se` sau `ca-east`.

3. Pregătiți datele în Recombee:

   ```bash
   python reduce_dataset.py
   python upload_catalog.py
   python generate_users.py
   ```

4. Creați în Recombee Admin UI → Scenarios scenariile `homepage-hybrid` și `similar-games` (vezi [Scenarii Recombee](#scenarii-recombee)).

5. Porniți aplicația:

   ```bash
   python app.py
   ```

   Aplicația rulează la http://127.0.0.1:5000.

## Date confidențiale

Tokenul privat Recombee, ID-ul bazei de date și cheia Flask stau doar în `.env`, care este în `.gitignore` și nu ajunge în repository. În cod nu apare nicio cheie: toate scripturile obțin clientul Recombee prin `config.get_client()`, care afișează un mesaj clar dacă lipsesc valori din `.env`.
