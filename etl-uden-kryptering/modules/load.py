"""Load stage: persist the transformed data as CSV and in MySQL.

Both destinations are rewritten from scratch on every run, as the assignment
requires: the pipeline describes the current state of the source, not a
history of it.
"""

import os

import mysql.connector
import pandas as pd
from sqlalchemy import create_engine

TABLE_NAME = "iris_setosa"


def transformed_filename(source_filename):
    """Build the output name from the input name.

    Neither name is hardcoded: whatever the source called the file, the
    transformed copy is that name with a "transformed_" prefix.
    """
    return "transformed_" + source_filename


def to_pandas(frame):
    """Collect a Spark DataFrame into a pandas DataFrame.

    Spark writes CSV as a folder of part-files, and writing to MySQL from
    Spark needs an extra Java driver. For 50 rows neither is worth the
    trouble, so we collect the data here and let pandas handle both outputs.
    On a dataset too large to collect, this is the line that would change.
    """
    return frame.toPandas()


def save_as_csv(frame, output_dir, source_filename):
    """Write the transformed data to Output_dir as a single CSV with headers."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    target = os.path.join(output_dir, transformed_filename(source_filename))

    # index=False: the row number is a pandas artefact, not an observation.
    # to_csv overwrites the file, which gives the required fresh start.
    frame.to_csv(target, index=False, encoding="utf-8")

    return target


def ensure_database(host, port, user, password, database):
    """Create the database if it does not exist yet.

    We connect without selecting a database, because you cannot create a
    database from inside the database you are creating. The name is checked
    rather than inserted blindly, since CREATE DATABASE cannot take a
    parameter the way a normal query can.
    """
    if not database.replace("_", "").isalnum():
        raise ValueError("Refusing suspicious database name: " + str(database))

    connection = mysql.connector.connect(
        host=host, port=port, user=user, password=password
    )
    try:
        cursor = connection.cursor()
        cursor.execute(
            "CREATE DATABASE IF NOT EXISTS `" + database + "` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        connection.commit()
    finally:
        connection.close()


def make_engine(host, port, user, password, database):
    """Build the SQLAlchemy connection that pandas uses for to_sql/read_sql."""
    url = "mysql+mysqlconnector://%s:%s@%s:%s/%s" % (user, password, host, port, database)
    return create_engine(url)


def save_to_mysql(frame, host, port, user, password, database, table=TABLE_NAME):
    """Write the transformed data to a MySQL table, replacing what was there.

    Returns the number of rows written.
    """
    ensure_database(host, port, user, password, database)

    engine = make_engine(host, port, user, password, database)
    try:
        # if_exists="replace" drops and recreates the table, which is the
        # overwrite-on-every-run behaviour the assignment asks for.
        frame.to_sql(table, engine, if_exists="replace", index=False)
    finally:
        engine.dispose()

    return len(frame)


def read_from_mysql(host, port, user, password, database, table=TABLE_NAME):
    """Read the table back out for visualisation.

    The charts are generated from the database rather than from the dataframe
    still in memory, so that what is plotted is provably what was stored.
    """
    engine = make_engine(host, port, user, password, database)
    try:
        return pd.read_sql("SELECT * FROM `" + table + "`", engine)
    finally:
        engine.dispose()
