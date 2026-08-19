"""Extract stage: fetch the flora dataset from the remote source.

The assignment asks for three interchangeable download methods so they can be
compared on security and robustness. main.py picks exactly one of them; the
reasoning for that choice is written there.

All three work the same way: given a URL and a folder, they write the file to
disk and return the path to it.
"""

import os
import shutil
import subprocess
from urllib.parse import urlparse

import requests
import wget

# The published file has no header row, so the column names come from the data
# scientist's note in the assignment and not from the file itself.
COLUMN_NAMES = ["sepal_length", "sepal_width", "petal_length", "petal_width", "species"]

# Download in 8 KB blocks. Small enough that a dropped connection wastes very
# little, large enough that we are not asking the system for one byte at a time.
CHUNK_SIZE = 8192

# Give up instead of hanging forever on a server that stops responding.
TIMEOUT_SECONDS = 30


class ExtractError(Exception):
    """Raised when a download cannot be completed."""


def filename_from_url(url):
    """Take the filename out of the URL.

    The assignment does not allow hardcoding the name: whatever the source
    calls the file is what we call it locally.
    """
    path = urlparse(url).path        # "/jbrownlee/Datasets/master/iris.csv"
    name = os.path.basename(path)    # "iris.csv"

    if name == "":
        raise ValueError("URL has no filename: " + url)

    return name


def require_https(url):
    """Refuse anything that is not HTTPS.

    Data in transit has to be encrypted and the server has to prove who it is.
    Over plain HTTP someone on the network could change the observations
    before they ever reach the pipeline, and no later check would notice.
    """
    scheme = urlparse(url).scheme

    if scheme != "https":
        raise ExtractError("Refusing non-HTTPS source: " + url)


def download_with_requests(url, target_dir):
    """Method 1 - the requests library.

    Security and data integrity:
        No shell is involved. The URL is a normal Python string handed to a
        Python library, never a word on a command line, so command-line
        injection is impossible here by construction. requests checks the
        server's certificate by default, so a fake server is rejected.

    Robustness:
        stream=True means the file is not loaded into memory in one piece.
        iter_content gives it to us in 8 KB blocks that we write as they
        arrive. The timeout covers both connecting and reading, so a stalled
        server raises an error instead of hanging. raise_for_status turns an
        HTTP error such as 404 into an exception, so we do not end up with a
        file full of error text.
    """
    require_https(url)
    target = os.path.join(target_dir, filename_from_url(url))

    response = requests.get(url, stream=True, timeout=TIMEOUT_SECONDS)
    try:
        response.raise_for_status()

        output_file = open(target, "wb")
        try:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                if chunk:  # skip empty keep-alive chunks
                    output_file.write(chunk)
        finally:
            output_file.close()
    finally:
        response.close()

    return target


def download_with_wget(url, target_dir):
    """Method 2 - the wget module for Python.

    Security and data integrity:
        Also pure Python, so again no shell and no injection. It does check
        certificates, but the module is a thin layer on top of urllib, it has
        had no new release since 2015, and it offers no way to set a timeout.

    Robustness:
        wget.download writes the file as it arrives, but there is no timeout
        and no retry. If the server stops responding, the program hangs.
        wget also invents a new filename when the target already exists, so we
        delete first and move the result into place to keep the name we want.
    """
    require_https(url)
    target = os.path.join(target_dir, filename_from_url(url))

    if os.path.exists(target):
        os.remove(target)

    downloaded = wget.download(url, out=target, bar=None)

    if downloaded != target:
        shutil.move(downloaded, target)

    return target


def download_with_curl(url, target_dir):
    """Method 3 - the external program curl, started with subprocess.

    Security and data integrity:
        This is the method where command-line injection is a real danger, so
        the defence has to be deliberate. The command is given as a LIST of
        separate words, and shell=False (the default) is relied on. That means
        no shell reads the URL, so a value like

            https://x/f.csv; rm -rf ~

        is handed to curl as one long argument instead of being split into a
        second command. Writing the command as one string with shell=True
        would be the classic mistake. "--proto =https" also stops curl from
        being redirected down to plain HTTP along the way.

    Robustness:
        curl writes the file as it downloads. "--retry 3" with a delay handles
        short network problems, "--max-time" limits the whole transfer, and
        "--fail" makes an HTTP error give a non-zero exit code instead of
        saving an error page. check=True turns that exit code into an
        exception.

    Portability:
        curl has to be installed on the machine, which makes this the least
        cross-platform of the three.
    """
    require_https(url)
    target = os.path.join(target_dir, filename_from_url(url))

    if shutil.which("curl") is None:
        raise ExtractError("curl is not installed on this system")

    command = [
        "curl",
        "--proto", "=https",    # refuse anything but HTTPS, also on redirects
        "--tlsv1.2",            # no obsolete TLS versions
        "--fail",               # HTTP 400 and up become a non-zero exit code
        "--location",           # follow redirects (still HTTPS only)
        "--retry", "3",
        "--retry-delay", "2",
        "--max-time", str(TIMEOUT_SECONDS),
        "--silent", "--show-error",
        "--output", target,
        url,
    ]

    # shell=False is the default, and that is the whole point: the list is run
    # directly, so no special character in the URL can ever be interpreted.
    subprocess.run(command, check=True, capture_output=True, text=True)

    return target


def add_column_names(csv_path, columns=COLUMN_NAMES):
    """Put a header row at the top of the file so it can be read on its own.

    The source publishes bare rows with no header. The assignment wants the
    stored file to have sensible column names, so we add them after the
    download instead of pretending the source gave them to us.

    Running the pipeline twice does not add the header twice.
    """
    input_file = open(csv_path, "r", encoding="utf-8")
    try:
        text = input_file.read()
    finally:
        input_file.close()

    header = ",".join(columns)

    if text.startswith(header):
        return csv_path

    if not text.endswith("\n"):
        text = text + "\n"

    output_file = open(csv_path, "w", encoding="utf-8")
    try:
        output_file.write(header + "\n" + text)
    finally:
        output_file.close()

    return csv_path
