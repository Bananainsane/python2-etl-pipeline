"""Load stage: persist the transformed data, encrypted, as CSV and in MySQL.

This is the iteration where the transformed observations are treated as
sensitive research material. Every value is encrypted before it leaves the
program, so neither the CSV on disk nor the database table holds readable
measurements.

Both destinations are rewritten from scratch on every run.
"""

import os

import mysql.connector
import pandas as pd
from sqlalchemy import create_engine

from modules import security

TABLE_NAME = "iris_setosa"

# Which columns hold numbers. Needed on the way back: everything is stored as
# ciphertext, so the original types must be restored after decryption or
# matplotlib would try to plot text.
NUMERIC_COLUMNS = ["sepal_length", "sepal_width", "petal_length", "petal_width"]


def transformed_filename(source_filename):
    """Build the output name from the input name, never hardcoded."""
    return "transformed_" + source_filename


def to_pandas(frame):
    """Collect a Spark DataFrame into a pandas DataFrame.

    Encryption happens one value at a time, so the data is brought into this
    program here. On a dataset too large for that, the encryption would have
    to move into Spark itself.
    """
    return frame.toPandas()


# ------------------------------------------------------------------ crypto

def encrypt_frame(frame, key):
    """Return a copy of the dataframe where every value is encrypted.

    Column NAMES are left readable on purpose. That the table contains flower
    measurements is not the secret - the measurements are.
    """
    encrypted = pd.DataFrame()

    for column in frame.columns:
        encrypted_values = []
        for value in frame[column]:
            encrypted_values.append(security.encrypt(str(value), key))
        encrypted[column] = encrypted_values

    return encrypted


def decrypt_frame(frame, key):
    """Reverse encrypt_frame and restore the numeric columns.

    If a value has been tampered with, security.decrypt raises here instead of
    handing back a plausible but wrong number. That is the whole reason an
    authenticated method was chosen - see modules/security.py.
    """
    decrypted = pd.DataFrame()

    for column in frame.columns:
        decrypted_values = []
        for token in frame[column]:
            decrypted_values.append(security.decrypt(token, key))
        decrypted[column] = decrypted_values

    # Everything came back as text; turn the measurements into numbers again.
    for column in NUMERIC_COLUMNS:
        if column in decrypted.columns:
            decrypted[column] = pd.to_numeric(decrypted[column])

    return decrypted


# ------------------------------------------------------------------ csv

def save_as_csv(frame, output_dir, source_filename, key):
    """Write the transformed data to Output_dir as an encrypted CSV.

    The file is still valid CSV with readable headers - every field is just
    base64 ciphertext. It can be opened in a spreadsheet without revealing a
    single measurement.
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    target = os.path.join(output_dir, transformed_filename(source_filename))

    # index=False: the row number is a pandas artefact, not an observation.
    # to_csv overwrites the file, which gives the required fresh start.
    encrypt_frame(frame, key).to_csv(target, index=False, encoding="utf-8")

    return target


def read_encrypted_csv(csv_path, key):
    """Read an encrypted CSV back and decrypt it."""
    return decrypt_frame(pd.read_csv(csv_path, dtype=str), key)


# ------------------------------------------------------------------ mysql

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


def save_to_mysql(frame, host, port, user, password, database, key, table=TABLE_NAME):
    """Write the encrypted data to MySQL, replacing the previous table.

    Every column lands as text, because ciphertext is not a number. The cost
    is real and worth saying out loud: SQL can no longer filter or sort on
    these columns.
    """
    ensure_database(host, port, user, password, database)

    engine = make_engine(host, port, user, password, database)
    try:
        # if_exists="replace" drops and recreates the table, which is the
        # overwrite-on-every-run behaviour the assignment asks for.
        encrypt_frame(frame, key).to_sql(table, engine, if_exists="replace", index=False)
    finally:
        engine.dispose()

    return len(frame)


def read_from_mysql(host, port, user, password, database, key, table=TABLE_NAME):
    """Read the table back and decrypt it, ready for plotting."""
    engine = make_engine(host, port, user, password, database)
    try:
        stored = pd.read_sql("SELECT * FROM `" + table + "`", engine)
    finally:
        engine.dispose()

    return decrypt_frame(stored, key)


def read_from_mysql_raw(host, port, user, password, database, table=TABLE_NAME):
    """Read the table WITHOUT decrypting, to show what is actually stored."""
    engine = make_engine(host, port, user, password, database)
    try:
        return pd.read_sql("SELECT * FROM `" + table + "`", engine)
    finally:
        engine.dispose()
