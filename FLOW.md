# Flowet i scriptet

Til fremlæggelsen. Følg `main.py` fra top til bund — alt andet er moduler, den
kalder.

---

## Overblik

```
python main.py
      │
      ▼
  main()                                     main.py
      │
      ├─ 1. run_extract()          ──────▶  modules/extract.py
      │      henter iris.csv fra nettet
      │      returnerer: sti til filen
      │
      ├─ 2. run_transform(sti)     ──────▶  modules/transform.py
      │      filtrerer til Iris-setosa
      │      returnerer: pandas dataframe
      │
      ├─ 3. run_load(frame, navn)  ──────▶  modules/load.py
      │      gemmer som CSV og i MySQL
      │      returnerer: ingenting
      │
      └─ 4. run_visualise()        ──────▶  modules/visualize.py
             læser TILBAGE fra MySQL
             gemmer tre PNG-filer
```

De fire trin kaldes efter hinanden i `main()`. Hvis ét fejler, fanger `try`
fejlen, skriver den ud og returnerer `1` som exit-kode.

---

## Hvilken form har data undervejs?

Det er det vigtigste at kunne svare på. Data skifter type fire gange:

| Trin | Hvad har vi | Type |
| --- | --- | --- |
| Efter extract | en fil på disken | sti (tekst) |
| Under transform | tabel i Spark | Spark DataFrame |
| Efter transform | tabel i hukommelsen | pandas DataFrame |
| Efter load | rækker i MySQL | database-tabel |
| Under visualise | tabel i hukommelsen igen | pandas DataFrame |

**Hvorfor to slags dataframes?** Spark er bygget til data der ikke kan være i
én maskines hukommelse. Vores 150 rækker kan sagtens, så når filtreringen er
overstået, henter vi resultatet ned i pandas med `toPandas()`, fordi pandas
snakker direkte med både MySQL og matplotlib. Spark lukkes derefter.

---

## Trin 1 — Extract

```python
downloaded = extract.download_with_requests(SOURCE_URL, INPUT_DIR)
extract.add_column_names(downloaded)
```

Hvad der sker inde i `download_with_requests`:

1. `require_https(url)` — afvis hvis adressen ikke er `https://`
2. `filename_from_url(url)` — hiv `iris.csv` ud af URL'en, så navnet ikke er
   hardkodet
3. `requests.get(url, stream=True, timeout=30)` — åbn forbindelsen, men hent
   ikke det hele på én gang
4. `for chunk in response.iter_content(8192)` — skriv 8 KB ad gangen til filen
5. returnér stien

Bagefter tilføjer `add_column_names` en header-linje, fordi kilden udgiver
rækkerne uden. Filen ender i `Input_dir/iris.csv`.

> **Spørgsmål du kan få:** *"Hvorfor requests og ikke curl?"*
> Fordi requests aldrig starter en shell, så command-line injection er umuligt
> ved konstruktion. Begrundelsen står som kommentar øverst i `run_extract()`.

---

## Trin 2 — Transform

```python
spark = transform.create_session()
raw = transform.read_csv(spark, csv_path)          # 150 rækker
filtered = transform.filter_species(transform.clean(raw))   # 50 rækker
return load.to_pandas(filtered)
spark.stop()
```

1. `create_session()` starter Spark lokalt (`local[*]` = brug alle kerner)
2. `read_csv()` læser filen med `header=True` og `inferSchema=True`, så tal
   bliver til tal og ikke tekst
3. `clean()` fjerner rækker med manglende målinger
4. `filter_species()` beholder kun `species == "Iris-setosa"`
5. `toPandas()` henter de 50 rækker ned i en pandas-dataframe
6. `spark.stop()` i en `finally`, så Spark altid lukkes — også ved fejl

> **Spørgsmål:** *"Hvorfor fjerner du ikke dubletter?"*
> Fordi `4.9, 3.1, 1.5, 0.1` optræder tre gange i datasættet, og to blomster
> kan godt måle det samme på én decimal. Det er ægte observationer.

---

## Trin 3 — Load

```python
csv_path = load.save_as_csv(frame, OUTPUT_DIR, source_filename)
rows = load.save_to_mysql(frame, host, port, user, password, database)
```

**CSV:** `transformed_filename()` sætter `transformed_` foran det originale
navn, så filen hedder `transformed_iris.csv`. `to_csv()` overskriver, hvilket
er det krævede "start forfra ved hver kørsel".

**MySQL:** i to skridt, og rækkefølgen er pointen:

1. `ensure_database()` forbinder **uden** at vælge en database og kører
   `CREATE DATABASE IF NOT EXISTS`. Man kan ikke oprette en database inde fra
   den database, man er ved at oprette.
2. `to_sql(..., if_exists="replace")` sletter tabellen og laver den forfra.

---

## Trin 4 — Visualise

```python
frame = load.read_from_mysql(...)      # læser TILBAGE fra databasen
visualize.scatter_plot(frame, CHART_DIR)
visualize.histogram(frame, CHART_DIR)
visualize.boxplots(frame, CHART_DIR)
```

**Den vigtigste detalje:** vi bruger ikke den dataframe, vi allerede har i
hukommelsen. Vi henter data ud af databasen igen.

Hvorfor? Fordi det beviser, at det der ligger i databasen faktisk er komplet
og brugbart. Havde load-trinnet tabt en kolonne, ville graferne afsløre det.
Genbrugte vi hukommelsen, ville vi tegne noget, der aldrig havde været i
databasen.

Hver af de tre funktioner tager en dataframe som parameter og ved intet om,
hvor den kommer fra.

---

## Version 2 — hvor kommer krypteringen ind?

**Kun i trin 3 og 4.** Extract, transform og visualize er uændrede filer.

```
run_load():
    key = security.load_or_create_key()
    encrypt_frame(frame, key)  ──▶  hver værdi krypteres for sig
    → CSV med ciphertext
    → MySQL med ciphertext

run_visualise():
    read_from_mysql_raw()   ──▶  viser hvad der FAKTISK står i tabellen
    read_from_mysql(key)    ──▶  dekrypterer undervejs
    → samme dataframe som version 1
    → samme tre grafer
```

`encrypt_frame()` løber kolonne for kolonne, værdi for værdi, og kalder
`security.encrypt(str(value), key)`. `decrypt_frame()` gør det omvendte og
laver til sidst målingerne om til tal igen med `pd.to_numeric()`, fordi alt
kommer tilbage som tekst.

> **Beviset:** de tre PNG-filer er byte-identiske mellem de to versioner.
> Samme data ind, samme billeder ud, ulæseligt undervejs.
>
> ```bash
> shasum -a256 etl-*/Output_dir/charts/*.png
> ```

---

## Hvis noget går galt

`main()` pakker alle fire trin ind i én `try`. Enhver fejl fanges, skrives ud
med sin type, og programmet slutter med exit-kode 1:

```python
try:
    downloaded = run_extract()
    frame = run_transform(downloaded)
    run_load(frame, os.path.basename(downloaded))
    run_visualise()
except Exception as error:
    print("Pipeline failed: " + type(error).__name__ + ": " + str(error))
    return 1
```

Der er ingen halvfærdig tilstand at rydde op i: CSV-filen og databasetabellen
skrives altid helt eller slet ikke.
