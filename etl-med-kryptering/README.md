# Version 2 — ETL med AES-kryptering

Kopi af [version 1](../etl-uden-kryptering/) med et ekstra `security`-modul.
Data krypteres før lagring — både i CSV-filen og i databasen — og dekrypteres
igen når diagrammerne genereres.

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 11)
python main.py            # kør pipelinen
python demo_security.py   # sammenlign de tre krypteringsmetoder
```

Se [hoved-README](../README.md) for den fulde begrundelse for valget af
AES-256-GCM.

## Forskellen fra version 1

| Fil | Ændring |
| --- | --- |
| `modules/security.py` | **ny** — AES-GCM, AES-CBC og Fernet bag samme grænseflade |
| `modules/load.py` | krypterer før skrivning, dekrypterer ved læsning |
| `main.py` | bygger cipheren og sender den til load-trinnet |
| `demo_security.py` | **ny** — sammenligning af de tre metoder |

`extract.py`, `transform.py` og `visualize.py` er uændrede. Det er selve
pointen med modulopdelingen: krypteringen berører kun det trin der gemmer og
henter data.

## Hvad kørslen giver

```
[load] encrypting with AES-256-GCM
[load] wrote encrypted transformed_iris.csv (50 rows)
[load] wrote 50 encrypted rows to naturcenter.iris_setosa
[visualise] stored value looks like: Pv8dulvZbxSw-MY4oqNTCFug4dv4gjfhC1bSOW...
[visualise] decrypted 50 rows back from MySQL
```

CSV-filen er stadig gyldig CSV med læsbare kolonnenavne — men ingen målinger:

```csv
sepal_length,sepal_width,petal_length,petal_width,species
hwBQn6WXnlAA4TXhQ0PkyQbmU0eU3mvEBMJPLxXydw==,jDJmMlpFrcnTBL3E8tDO5iVjeZE36DjZReQu9_BIpA==,...
```

Kolonnenavnene er bevidst ikke krypteret. At tabellen indeholder
blomstermålinger er ikke hemmeligheden — målingerne er.

## Nøglen

Læses fra miljøvariablen `PIPELINE_KEY` (base64, 32 bytes), ellers genereres
en og gemmes i `.pipeline_key` med rettigheder `0600`.

**`.pipeline_key` er gitignoreret.** Kører du pipelinen første gang, oprettes
en ny nøgle — og data krypteret med den gamle kan så ikke længere læses. Det
er tilsigtet: nøglen hører ikke til i et repository.
