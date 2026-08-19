#!/usr/bin/env python3
"""Compare the three encryption methods side by side.

Run this to show why AES-256-GCM was chosen:

    python demo_security.py

It encrypts the same value with all three methods, compares how much space
each one uses, and then changes one bit in each result to show which methods
notice and which do not.
"""

import base64
import sys

from modules import security

SAMPLE_VALUE = "5.1"
SAMPLE_ROW = "sepal_length=5.1,sepal_width=3.5"   # 32 characters = two AES blocks

LINE = "=" * 72

# Where the IV or nonce sits inside each format, counted in bytes.
IV_POSITION = {"gcm": 0, "cbc": 0, "fernet": 9}


def show_size(key):
    print(LINE)
    print("1. SIZE - a measurement is only three characters long")
    print(LINE)
    print("   plaintext: '" + SAMPLE_VALUE + "' (" + str(len(SAMPLE_VALUE)) + " bytes)")
    print("")

    for method in ["gcm", "cbc", "fernet"]:
        token = security.encrypt(SAMPLE_VALUE, key, method)
        size = len(base64.urlsafe_b64decode(token))
        overhead = size - len(SAMPLE_VALUE)

        name = security.METHOD_NAMES[method]
        print("   " + name.ljust(36) + str(size).rjust(3) +
              " bytes  (+" + str(overhead) + " overhead)")

    print("")
    print("   Fernet spends 8 of its extra bytes on a timestamp that this")
    print("   dataset has no use for, and would rather not record.")
    print("")


def show_repeated_values(key):
    print(LINE)
    print("2. EQUAL VALUES - the same measurement encrypted twice")
    print(LINE)

    first = security.encrypt(SAMPLE_VALUE, key, "gcm")
    second = security.encrypt(SAMPLE_VALUE, key, "gcm")

    print("   " + first[:46])
    print("   " + second[:46])
    print("")
    print("   the same? " + str(first == second))
    print("   A new nonce for every value means two flowers with the same")
    print("   petal width do not get the same ciphertext. A method that always")
    print("   gave the same result would show which rows share a value, and")
    print("   for 50 rows that is enough to work out the distribution.")
    print("")


def show_tampering(key):
    print(LINE)
    print("3. TAMPERING - change one bit and decrypt again")
    print(LINE)
    print("   plaintext: '" + SAMPLE_ROW + "'")
    print("")

    for method in ["gcm", "cbc", "fernet"]:
        name = security.METHOD_NAMES[method]

        token = security.encrypt(SAMPLE_ROW, key, method)
        raw = bytearray(base64.urlsafe_b64decode(token))

        # Flip a single bit in the IV or nonce.
        raw[IV_POSITION[method]] = raw[IV_POSITION[method]] ^ 1

        tampered = base64.urlsafe_b64encode(bytes(raw)).decode("ascii")

        try:
            recovered = security.decrypt(tampered, key, method)
            print("   " + name.ljust(36) + "NO ERROR")
            print("   " + " ".ljust(36) + "-> '" + recovered + "'")
        except security.CryptoError:
            print("   " + name.ljust(36) + "rejected")

    print("")
    print("   AES-CBC gave back changed data and reported success. For research")
    print("   measurements that is the worst possible outcome: a wrong number")
    print("   that still looks like a measurement and still gets plotted.")
    print("   That is why the pipeline uses a method with authentication.")
    print("")


def main():
    key = security.load_or_create_key()

    print("")
    print(LINE)
    print("Encryption comparison - the pipeline uses " +
          security.METHOD_NAMES[security.CHOSEN_METHOD])
    print(LINE)
    print("")

    show_size(key)
    show_repeated_values(key)
    show_tampering(key)

    print(LINE)
    print("Conclusion: AES-256-GCM. It checks that the data has not been")
    print("changed, it uses the least extra space of the methods that do that,")
    print("it has no padding to attack, it uses the full 256-bit key, and it")
    print("gives every value its own nonce. Fernet is a reasonable second")
    print("choice. Plain AES-CBC is not usable for data where being correct")
    print("is the whole point.")
    print(LINE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
