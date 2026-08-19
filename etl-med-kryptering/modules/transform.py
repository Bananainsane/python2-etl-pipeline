"""Transform stage: clean and filter the raw observations with PySpark.

The customer only wants observations of one species, so this stage is really
just a filter. PySpark is used because the assignment asks for it, and because
the same code would still work if the nature centre's dataset grew past what
fits in one machine's memory.
"""

from pyspark.sql import SparkSession

SPECIES_OF_INTEREST = "Iris-setosa"


def create_session(app_name="FloraETL"):
    """Start a local Spark session.

    "local[*]" runs Spark inside this program using every available processor
    core. No cluster is needed for 150 rows, but nothing below assumes that.
    """
    return (
        SparkSession.builder
        .appName(app_name)
        .master("local[*]")
        .config("spark.sql.shuffle.partitions", "4")  # 200 is the default and far too many here
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )


def read_csv(spark, csv_path):
    """Read the downloaded CSV into a Spark dataframe.

    header=True because the extract stage added the column names.
    inferSchema=True so the four measurements arrive as numbers instead of
    text - otherwise every later comparison and every chart would treat "10"
    as smaller than "9".
    """
    return (
        spark.read
        .option("header", True)
        .option("inferSchema", True)
        .csv(csv_path)
    )


def filter_species(frame, species=SPECIES_OF_INTEREST):
    """Keep only the rows for the species the customer asked for."""
    return frame.filter(frame["species"] == species)


def clean(frame):
    """Drop rows that cannot be used for analysis.

    A row missing a measurement would quietly pull an average or a boxplot in
    the wrong direction, so it is removed here instead of being worked around
    in every chart.

    Note what is deliberately NOT done: identical rows are kept. Two flowers
    can genuinely measure the same to one decimal - 4.9, 3.1, 1.5, 0.1 appears
    three times in this dataset - and removing them would throw away real
    observations. Removing duplicates makes sense when a row is an event that
    might have been delivered twice, not when a row is a measured flower.
    """
    return frame.dropna()


def transform(spark, csv_path):
    """Run the whole transform stage: read, clean, filter."""
    raw = read_csv(spark, csv_path)
    cleaned = clean(raw)
    return filter_species(cleaned)
