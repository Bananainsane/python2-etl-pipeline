# Version 1 — ETL uden kryptering

Første iteration af flora-pipelinen. Data gemmes i klartekst i både CSV og
MySQL.

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 11)
python main.py
```

Se [hoved-README](../README.md) for installation, arkitektur og begrundelser.

## Hvad kørslen giver

```
[extract] downloading https://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv
[extract] saved iris.csv (4,608 bytes) to Input_dir/
[transform] starting Spark session
[transform] 150 observations in, 50 Iris-setosa kept
[load] wrote transformed_iris.csv (50 rows)
[load] wrote 50 rows to naturcenter.iris_setosa
[visualise] read 50 rows back from MySQL
[visualise] scatter_sepal_vs_petal_length.png
[visualise] histogram_petal_width.png
[visualise] boxplots_all_measurements.png
```

`Output_dir/transformed_iris.csv` er læsbar:

```csv
sepal_length,sepal_width,petal_length,petal_width,species
5.1,3.5,1.4,0.2,Iris-setosa
4.9,3.0,1.4,0.2,Iris-setosa
```

Det er præcis det, version 2 laver om på.
