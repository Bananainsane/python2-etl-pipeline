#!/usr/bin/env python3
"""Show that all three download methods work, and how they are protected.

This covers the first two points in the assessment criteria:

    "Alle 3 extract-metoder virker korrekt og downloader filen"
    "Du skal vise hvordan du i din kode, loeser punkterne under
     'Overvejelser til din implementation' for koerslen"

Run:  python demo_extract.py
"""

import os
import sys
import time

from modules import extract

SOURCE_URL = "https://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, "Input_dir")

LINE = "=" * 70


def count_lines(path):
    handle = open(path, "r", encoding="utf-8")
    try:
        return len(handle.read().strip().split("\n"))
    finally:
        handle.close()


def show_all_three_methods():
    """Run each download method in turn and report what came back."""
    print(LINE)
    print("1. ALL THREE DOWNLOAD METHODS")
    print(LINE)
    print("   source: " + SOURCE_URL)
    print("")

    methods = [
        ("requests", extract.download_with_requests),
        ("wget", extract.download_with_wget),
        ("subprocess + curl", extract.download_with_curl),
    ]

    for name, download in methods:
        target = os.path.join(INPUT_DIR, "iris.csv")

        # Delete first, so each method really downloads the file itself
        # instead of finding one that is already there.
        if os.path.exists(target):
            os.remove(target)

        started = time.time()
        path = download(SOURCE_URL, INPUT_DIR)
        extract.add_column_names(path)
        elapsed = time.time() - started

        size = os.path.getsize(path)
        lines = count_lines(path)
        filename = os.path.basename(path)

        print("   " + name.ljust(20) + "OK   " + filename +
              "   " + str(size) + " bytes   " + str(lines) + " lines   " +
              ("%.2f" % elapsed) + "s")

    print("")
    print("   All three produce the same file: 151 lines, which is the header")
    print("   plus 150 observations. The filename comes from the URL, not from")
    print("   the code.")
    print("")


def show_injection_defence():
    """Show that a hostile URL cannot become a second shell command."""
    print(LINE)
    print("2. COMMAND-LINE INJECTION - the curl method")
    print(LINE)

    hostile = "https://raw.githubusercontent.com/x/iris.csv; touch /tmp/PWNED"
    marker = "/tmp/PWNED"

    if os.path.exists(marker):
        os.remove(marker)

    print("   URL used: " + hostile)
    print("")

    try:
        extract.download_with_curl(hostile, INPUT_DIR)
        print("   download returned without error")
    except Exception as error:
        print("   rejected: " + type(error).__name__)

    print("   was /tmp/PWNED created? " + str(os.path.exists(marker)))
    print("")
    print("   The file was not created. subprocess.run receives a LIST of")
    print("   arguments and shell=False, so no shell ever reads the URL. The")
    print("   whole string after the semicolon is handed to curl as part of")
    print("   one argument. Writing the same command as a single string with")
    print("   shell=True would have run 'touch /tmp/PWNED' as its own command.")
    print("")


def show_https_requirement():
    """Show that plain HTTP is refused before any request is made."""
    print(LINE)
    print("3. HTTPS UNDER TRANSPORT")
    print(LINE)

    insecure = "http://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv"
    print("   URL used: " + insecure)
    print("")

    for name, download in [
        ("requests", extract.download_with_requests),
        ("wget", extract.download_with_wget),
        ("curl", extract.download_with_curl),
    ]:
        try:
            download(insecure, INPUT_DIR)
            print("   " + name.ljust(12) + "accepted - THIS WOULD BE A BUG")
        except extract.ExtractError as error:
            print("   " + name.ljust(12) + "refused: " + str(error)[:44])

    print("")
    print("   Over plain HTTP someone on the network could change the")
    print("   measurements before they reach the pipeline, and nothing later")
    print("   in the program could detect it. All three methods check the")
    print("   scheme before opening a connection.")
    print("")


def show_robustness():
    """Explain how each method behaves when the download is interrupted."""
    print(LINE)
    print("4. ROBUSTNESS - what happens if the download is interrupted")
    print(LINE)
    print("")
    print("   method              timeout   retry   streams in blocks")
    print("   " + "-" * 56)
    print("   requests            yes       no      yes, " +
          str(extract.CHUNK_SIZE) + " bytes at a time")
    print("   wget                NO        no      yes")
    print("   subprocess + curl   yes       yes     yes")
    print("")
    print("   None of the three loads the whole file into memory first. The")
    print("   difference is what happens when the server stops responding:")
    print("   requests and curl raise an error after " +
          str(extract.TIMEOUT_SECONDS) + " seconds, while wget")
    print("   waits forever. curl also retries three times by itself.")
    print("")


def main():
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR)

    print("")
    print(LINE)
    print("Extract stage - demonstration")
    print(LINE)
    print("")

    show_all_three_methods()
    show_injection_defence()
    show_https_requirement()
    show_robustness()

    print(LINE)
    print("main.py uses requests. It is the only one of the three that both")
    print("avoids the shell completely and has a real timeout. curl is close,")
    print("but it needs an active defence against injection and it has to be")
    print("installed on the machine. wget has no timeout at all.")
    print(LINE)
    print("")

    # Leave a good file behind, so the pipeline can run straight after.
    path = extract.download_with_requests(SOURCE_URL, INPUT_DIR)
    extract.add_column_names(path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
