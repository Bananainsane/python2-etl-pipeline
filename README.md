# Flora datapipeline — Python II

ETL-pipeline til et naturcenter, der overvåger og dokumenterer blomsterdata
til forskningsbrug. Observationer hentes fra en international datakilde,
filtreres til arten *Iris-setosa*, gemmes i MySQL og præsenteres som tre
diagrammer.

Afleveringen indeholder **to versioner** af samme pipeline:

| Mappe | Beskrivelse |
| --- | --- |
| [`etl-uden-kryptering/`](etl-uden-kryptering/) | Første iteration. Data gemmes i klartekst. |
| [`etl-med-kryptering/`](etl-med-kryptering/) | Anden iteration. Data AES-krypteres før lagring, og dekrypteres igen ved visualisering. |

---

## Hurtig start

```bash
cd ~/Skole/python2
export JAVA_HOME=$(/usr/libexec/java_home -v 11)   # macOS
source .venv/bin/activate

cd etl-uden-kryptering
python demo_extract.py      # alle tre extract-metoder
python main.py              # hele pipelinen

cd ../etl-med-kryptering
python demo_security.py     # de tre krypteringsmetoder
python main.py              # krypteret pipeline
```

De to første linjer køres én gang per terminal. Uden `JAVA_HOME` kan PySpark
ikke finde Java og fejler ved opstart.

Tjek at databasen svarer, før du starter:

```bash
mysqladmin ping        # forventer: mysqld is alive
```

---

## Installation

Kræver **Python 3.11**, **Java 11** (PySpark) og en kørende **MySQL**-server.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Java skal kunne findes af PySpark:

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 11)    # macOS
# export JAVA_HOME=/usr/lib/jvm/java-11-openjdk     # Linux
```

MySQL startes lokalt. Pipelinen opretter selv databasen, hvis den ikke findes:

```bash
brew services start mysql          # macOS
# sudo systemctl start mysql       # Linux
```

## Kørsel

```bash
cd etl-uden-kryptering   # eller etl-med-kryptering
python main.py
```

Databaseforbindelsen konfigureres med miljøvariabler, så der ikke ligger
adgangskoder i koden:

| Variabel | Standard |
| --- | --- |
| `MYSQL_HOST` | `127.0.0.1` |
| `MYSQL_PORT` | `3306` |
| `MYSQL_USER` | `root` |
| `MYSQL_PASSWORD` | *(tom)* |
| `MYSQL_DATABASE` | `naturcenter` |

```bash
MYSQL_USER=hans MYSQL_PASSWORD=hemmelig python main.py
```

---

## Arkitektur

```
main.py                     orkestrerer de fire trin
modules/
├── extract.py              hent data fra kilden          (3 metoder)
├── transform.py            rens og filtrer med PySpark
├── load.py                 gem som CSV og i MySQL
├── visualize.py            scatter, histogram, boxplots
└── security.py             AES-kryptering  (kun version 2, 3 metoder)
Input_dir/                  rå data som hentet
Output_dir/                 transformeret CSV
Output_dir/charts/          de tre diagrammer som PNG
```

Hvert modul kan bruges alene og kender ikke de andre trin. `visualize.py` ved
for eksempel ikke, om dens dataframe kommer fra en database, en fil eller en
test — den tager en dataframe som parameter og tegner.

---

## De fire trin

### Extract

Data hentes fra
`https://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv`.

Tre metoder er implementeret, så de kan sammenlignes:

| Metode | Bibliotek | Injection-risiko | Timeout | Retry | Cross-platform |
| --- | --- | --- | --- | --- | --- |
| 1 | `requests` | ingen (ingen shell) | ja | nej¹ | ja |
| 2 | `wget` | ingen (ingen shell) | **nej** | nej | ja |
| 3 | `subprocess` + `curl` | reel, afværget² | ja | ja | nej |

¹ Ikke nødvendigt her; kilden er stabil, og en fejl kaster en exception.
² Argumentliste i stedet for streng, `shell=False`, og `--proto =https`.

`main.py` bruger **metode 1 (`requests`)**. Begrundelsen står som kommentar i
`run_extract()` — kort fortalt: ingen shell betyder at command-line injection
er umulig *ved konstruktion* frem for ved omhyggelig citering, og `requests`
er den eneste af de tre der giver både timeout og streaming i blokke.

Filen gemmes i `Input_dir/` under **samme navn som i URL'en** — intet er
hardkodet. Kilden udgiver rækkerne uden header, så kolonnenavnene tilføjes
efter download.

### Transform

PySpark læser CSV'en og filtrerer til `species == "Iris-setosa"`. 150
observationer ind, 50 ud.

Rækker med manglende målinger fjernes. **Dubletter fjernes bevidst ikke**:
`4.9, 3.1, 1.5, 0.1` optræder tre gange i datasættet, og to blomster kan
udmærket måle det samme på én decimal. At fjerne dem ville smide ægte
observationer væk.

### Load

- **CSV** gemmes i `Output_dir/` som `transformed_iris.csv` — navnet afledes
  af inputfilen med præfikset `transformed_`.
- **MySQL**: databasen oprettes automatisk hvis den ikke findes, og tabellen
  overskrives ved hver kørsel.

### Visualisering

Tre metoder, der hver tager en dataframe som parameter:

| Metode | Diagram |
| --- | --- |
| `scatter_plot()` | sepal_length mod petal_length |
| `histogram()` | petal_width, 10 søjler |
| `boxplots()` | 2×2 med alle fire målinger |

Data læses **tilbage fra databasen** før tegning — ikke fra dataframen i
hukommelsen. Det beviser at det lagrede data er komplet og brugbart, hvilket
er hele pointen med load-trinnet.

Matplotlib bruger `Agg`-backend, så pipelinen kører på en headless Linux-server
uden X11.

---

## Kryptering (version 2)

`modules/security.py` implementerer tre symmetriske AES-metoder bag samme
grænseflade:

| Metode | Autentificeret | Overhead på `"5.1"` | Padding |
| --- | --- | --- | --- |
| AES-256-GCM | **ja** (indbygget tag) | +28 bytes | nej |
| AES-256-CBC | nej | +29 bytes | PKCS7 |
| Fernet (AES-128-CBC + HMAC) | ja | +70 bytes | PKCS7 |

Pipelinen bruger **AES-256-GCM**. Den fulde begrundelse står i
`security.py`, men kernen er:

> Forskningsdata der er stille forkert, er værre end forskningsdata der
> mangler. Ren CBC kan ikke skelne: vend én bit i ciphertexten, og `5.1` kan
> blive til `9.1` — stadig en gyldig måling, som tegnes uden indvending.
> GCM's autentificeringstag gør det til en exception i stedet.

Kør sammenligningen selv:

```bash
cd etl-med-kryptering
python demo_security.py
```

Den viser blandt andet manipulationstesten, hvor AES-CBC returnerer
`'repal_length=5.1,...'` **uden fejl**, mens GCM og Fernet afviser.

Hver værdi krypteres for sig med sin egen nonce, så to blomster med samme
petal_width ikke giver samme ciphertext. Prisen er reel og værd at nævne:
krypterede kolonner kan ikke længere filtreres eller sorteres i SQL.

Nøglen læses fra `PIPELINE_KEY` (base64) eller genereres til `.pipeline_key`
med rettigheder `0600`. Filen er gitignoreret og følger ikke med afleveringen.

---

## Verifikation

De tre diagrammer fra version 2 er **byte-identiske** med dem fra version 1:

```bash
shasum -a256 etl-*/Output_dir/charts/*.png
```

Det er beviset for, at krypteringen og dekrypteringen er korrekt hele vejen
igennem — samme data ind, samme billeder ud, men ulæseligt undervejs.

---

## Målpinde

| # | Målpind | Hvor |
| --- | --- | --- |
| 1 | Datapipeline efter ETL-mønsteret | `main.py` |
| 2 | Egne moduler til genbrug | `modules/` |
| 3 | Hente data sikkert og robust fra netværk | `extract.py` |
| 4 | Databehandling med pandas/PySpark | `transform.py` |
| 5 | Kryptografi i pipelinen | `security.py` |
| 6 | Databaser og SQL fra Python | `load.py` |
| 7 | Grafisk visualisering | `visualize.py` |
