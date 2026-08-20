#!/usr/bin/env python3
"""Flora data pipeline - Extract, Transform, Load, Visualise.

Built for a nature centre that monitors and documents flower observations.
The observations are published as a CSV without headers by an international
source. The centre only cares about the species Iris-setosa, wants the result
in a database so it can be queried with SQL, and wants three charts from it.

Second version: the transformed observations turned out to be sensitive
research material, so they are encrypted before being written to the file and
to the database, and decrypted again when they are read back for the charts.
See modules/security.py for the three methods that were considered and why
AES-256-GCM was chosen.

Run:  python main.py            run the pipeline
      python demo_security.py   compare the three encryption methods
"""

import os
import sys

from modules import extract, load, security, transform, visualize

SOURCE_URL = "https://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "Input_dir")
OUTPUT_DIR = os.path.join(BASE_DIR, "Output_dir")
CHART_DIR = os.path.join(OUTPUT_DIR, "charts")

# The database settings are read from the environment so no password ends up
# in the source code. The defaults match a normal local MySQL.
DB_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
DB_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
DB_USER = os.environ.get("MYSQL_USER", "root")
DB_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
DB_NAME = os.environ.get("MYSQL_DATABASE", "naturcenter")


def run_extract():
    """Download the dataset and store it in Input_dir with column names.

    -----------------------------------------------------------------
    Which download method - requests, wget or subprocess with curl?
    -----------------------------------------------------------------
    All three are written in modules/extract.py. This pipeline uses
    requests, for three reasons:

    1. SECURITY.
       requests takes the URL as a normal Python string and never starts a
       shell, so command-line injection is impossible because of how it works,
       not because we remembered to quote something. The curl method has to
       defend itself actively (argument list, shell=False, --proto =https).
       That defence is correct, but it is a defence, and the next person to
       edit the file can remove it by accident. requests also checks the
       server certificate by default and cannot lose that by accident.

    2. ROBUSTNESS.
       requests has a real timeout on both connecting and reading, and
       stream=True writes the file in 8 KB blocks instead of holding it all in
       memory. wget has neither: no timeout and no retry, so a server that
       stops answering leaves the program hanging forever. curl handles
       retries well, which makes it the closest competitor.

    3. PORTABILITY.
       The customer runs Linux, but this was developed on macOS and may be
       tested on Windows. requests and wget are pure Python and run
       everywhere. curl is a separate program that has to be installed, and
       its options are not identical on every system.

    The risks of the other two, said plainly:
      - wget: no new release since 2015, no timeout, no retry. A network
        problem gives a hanging program instead of an error message.
      - curl with subprocess: correct as written here, but one edit away from
        being dangerous. If someone later rewrites the argument list as one
        string with shell=True, a hostile URL becomes a way to run any command
        on the machine. It also needs curl installed, which makes it the least
        portable.
    """
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR)

    print("[extract] downloading " + SOURCE_URL)
    downloaded = extract.download_with_requests(SOURCE_URL, INPUT_DIR)

    # The source publishes bare rows, so the header is added here.
    extract.add_column_names(downloaded)

    size = os.path.getsize(downloaded)
    name = os.path.basename(downloaded)
    print("[extract] saved " + name + " (" + str(size) + " bytes) to Input_dir/")

    return downloaded


def run_transform(csv_path):
    """Filter the observations down to the species the customer asked for."""
    print("[transform] starting Spark session")
    spark = transform.create_session()

    try:
        raw = transform.read_csv(spark, csv_path)
        total = raw.count()

        filtered = transform.filter_species(transform.clean(raw))
        kept = filtered.count()

        print("[transform] " + str(total) + " observations in, " +
              str(kept) + " Iris-setosa kept")

        # Collect the data into pandas while Spark is still running - the
        # dataframe is needed after the session has been closed.
        return filtered.toPandas()
    finally:
        spark.stop()


def run_load(frame, source_filename):
    """Encrypt the result, then write it to Output_dir and to MySQL.

    The key is read once and given to both writers, so the file and the
    database are protected with the same key and the same method.
    """
    key = security.load_or_create_key()
    method_name = security.METHOD_NAMES[security.CHOSEN_METHOD]
    print("[load] encrypting with " + method_name)

    csv_path = load.save_as_csv(frame, OUTPUT_DIR, source_filename, key)
    print("[load] wrote encrypted " + os.path.basename(csv_path) +
          " (" + str(len(frame)) + " rows)")

    rows = load.save_to_mysql(
        frame,
        host=DB_HOST, port=DB_PORT, user=DB_USER,
        password=DB_PASSWORD, database=DB_NAME, key=key,
    )
    print("[load] wrote " + str(rows) + " encrypted rows to " +
          DB_NAME + "." + load.TABLE_NAME)


def run_visualise():
    """Read the data back out of MySQL and draw the three charts.

    Reading from the database instead of reusing the dataframe still in memory
    is on purpose: it proves the stored data is complete, can be decrypted and
    has not been changed, which is the whole point of the load stage in this
    version.
    """
    key = security.load_or_create_key()

    # First show what is really stored in the table: ciphertext, not numbers.
    stored = load.read_from_mysql_raw(
        host=DB_HOST, port=DB_PORT, user=DB_USER,
        password=DB_PASSWORD, database=DB_NAME,
    )
    sample = stored["sepal_length"][0]
    print("[visualise] stored value looks like: " + sample[:38] + "...")

    # Decrypt on the way in. If a value had been changed, this raises an error
    # instead of giving back a wrong number that still looks believable.
    frame = load.read_from_mysql(
        host=DB_HOST, port=DB_PORT, user=DB_USER,
        password=DB_PASSWORD, database=DB_NAME, key=key,
    )
    print("[visualise] decrypted " + str(len(frame)) + " rows back from MySQL")

    charts = [
        visualize.scatter_plot(frame, CHART_DIR),
        visualize.histogram(frame, CHART_DIR),
        visualize.boxplots(frame, CHART_DIR),
    ]

    for path in charts:
        print("[visualise] " + os.path.basename(path))


def main():
    print("=" * 62)
    print("Flora data pipeline - Extract, Transform, Load, Visualise")
    print("=" * 62)

    try:
        downloaded = run_extract()
        frame = run_transform(downloaded)
        run_load(frame, os.path.basename(downloaded))
        run_visualise()
    except Exception as error:
        print("")
        print("Pipeline failed: " + type(error).__name__ + ": " + str(error))
        return 1

    print("=" * 62)
    print("Done. The charts are in Output_dir/charts/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
