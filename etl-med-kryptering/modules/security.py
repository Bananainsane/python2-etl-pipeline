"""Security module: symmetric encryption of the transformed observations.

The nature centre's transformed data turned out to be sensitive research
material, so it must be protected at rest — both in the CSV file and in the
database.

Three AES-based methods are implemented so they can be compared. The pipeline
uses exactly one; see CHOSEN_METHOD near the bottom of this file for which,
and why it fits this particular data.

Every method has the same shape:
    encrypt_xxx(plaintext, key)  ->  base64 text, safe for CSV and SQL
    decrypt_xxx(token, key)      ->  the original text
"""

import base64
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_ENV_VAR = "PIPELINE_KEY"
KEY_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".pipeline_key")

AES_KEY_BYTES = 32    # AES-256
GCM_NONCE_BYTES = 12  # 96 bits, the size NIST specifies for GCM
CBC_IV_BYTES = 16     # one AES block


class CryptoError(Exception):
    """Raised when data cannot be encrypted or decrypted."""


# ---------------------------------------------------------------- key handling

def load_or_create_key():
    """Return the 32-byte master key, creating one on first run.

    Order of preference:
      1. The PIPELINE_KEY environment variable (base64). This is how a key
         would be supplied in production — from a secrets manager, never from
         a file sitting next to the data it protects.
      2. A local key file, created with owner-only permissions.

    The key is never committed: .pipeline_key is in .gitignore.
    """
    from_env = os.environ.get(KEY_ENV_VAR)
    if from_env:
        key = base64.urlsafe_b64decode(from_env)
        if len(key) != AES_KEY_BYTES:
            raise CryptoError(KEY_ENV_VAR + " must decode to 32 bytes")
        return key

    if os.path.exists(KEY_FILE):
        with open(KEY_FILE, "rb") as handle:
            return base64.urlsafe_b64decode(handle.read())

    # os.urandom is the operating system's secure random source.
    # random.random() would be predictable and must never be used for keys.
    key = os.urandom(AES_KEY_BYTES)

    with open(KEY_FILE, "wb") as handle:
        handle.write(base64.urlsafe_b64encode(key))
    os.chmod(KEY_FILE, 0o600)  # owner read/write only

    return key


# ---------------------------------------------------------------- method 1

def encrypt_gcm(plaintext, key):
    """AES-256 in GCM mode — authenticated encryption.

    GCM gives confidentiality AND integrity in one operation. It appends a
    16-byte authentication tag computed over the ciphertext, so any later
    change to the data is detected when we decrypt.

    A fresh 12-byte nonce is generated for every value and stored in front of
    the ciphertext. The nonce does not need to be secret, but it must never
    repeat under the same key: reusing one in GCM leaks the XOR of the two
    plaintexts.

    GCM uses no padding, so the padding attacks that affect CBC do not apply,
    and the result is only 28 bytes longer than the input.
    """
    nonce = os.urandom(GCM_NONCE_BYTES)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_gcm(token, key):
    """Reverse encrypt_gcm. Raises if the data was altered."""
    raw = base64.urlsafe_b64decode(token)
    nonce = raw[:GCM_NONCE_BYTES]
    ciphertext = raw[GCM_NONCE_BYTES:]

    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, None)
    except Exception:
        raise CryptoError("GCM authentication failed - the data was altered")

    return plaintext.decode("utf-8")


# ---------------------------------------------------------------- method 2

def encrypt_cbc(plaintext, key):
    """AES-256 in CBC mode — confidentiality only.

    Implemented for comparison. CBC hides the content but says nothing about
    whether it arrived intact: there is no authentication tag, so changing a
    byte in the ciphertext silently changes the decrypted text instead of
    raising an error.

    CBC also needs the data padded up to a whole number of 16-byte blocks
    (PKCS7 here). That padding has historically been the way in for
    "padding oracle" attacks, where an attacker who can tell "bad padding"
    apart from "bad data" can decrypt without knowing the key.

    The IV must be unpredictable, not merely unique.
    """
    iv = os.urandom(CBC_IV_BYTES)

    padder = padding.PKCS7(algorithms.AES.block_size).padder()
    padded = padder.update(plaintext.encode("utf-8")) + padder.finalize()

    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()

    return base64.urlsafe_b64encode(iv + ciphertext).decode("ascii")


def decrypt_cbc(token, key):
    """Reverse encrypt_cbc.

    Note what this can and cannot detect: a broken padding raises, but a
    change inside the message body does not. See demo_security.py.
    """
    raw = base64.urlsafe_b64decode(token)
    iv = raw[:CBC_IV_BYTES]
    ciphertext = raw[CBC_IV_BYTES:]

    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()

    unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
    try:
        plaintext = unpadder.update(padded) + unpadder.finalize()
    except ValueError:
        raise CryptoError("CBC padding invalid")

    return plaintext.decode("utf-8")


# ---------------------------------------------------------------- method 3

def encrypt_fernet(plaintext, key):
    """Fernet — AES-128-CBC with an HMAC-SHA256 authentication tag.

    Fernet is a ready-made recipe rather than a raw cipher mode. It wraps
    AES-CBC, adds the padding, appends an HMAC and a timestamp, and picks the
    IV for you. That makes it the hardest of the three to use incorrectly.

    The trade-offs for this data:
      - It splits the 32-byte key in two, 16 bytes for AES and 16 for the
        HMAC, so the cipher is AES-128 and not AES-256.
      - Each token carries a version byte, an 8-byte timestamp, a 16-byte IV
        and a 32-byte HMAC: about 70 bytes of overhead against 28 for GCM.
      - The timestamp records when each value was encrypted, which this
        dataset has no use for.
    """
    fernet = Fernet(base64.urlsafe_b64encode(key))
    return fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_fernet(token, key):
    """Reverse encrypt_fernet. Raises if the token was altered."""
    fernet = Fernet(base64.urlsafe_b64encode(key))

    try:
        plaintext = fernet.decrypt(token.encode("ascii"))
    except InvalidToken:
        raise CryptoError("Fernet token invalid or tampered with")

    return plaintext.decode("utf-8")


# ---------------------------------------------------------------- the choice

# Look-up tables so the three methods can be selected by name.
ENCRYPT_METHODS = {
    "gcm": encrypt_gcm,
    "cbc": encrypt_cbc,
    "fernet": encrypt_fernet,
}

DECRYPT_METHODS = {
    "gcm": decrypt_gcm,
    "cbc": decrypt_cbc,
    "fernet": decrypt_fernet,
}

METHOD_NAMES = {
    "gcm": "AES-256-GCM",
    "cbc": "AES-256-CBC",
    "fernet": "Fernet (AES-128-CBC + HMAC-SHA256)",
}

# ---------------------------------------------------------------------------
# WHY AES-256-GCM FOR THIS DATA
# ---------------------------------------------------------------------------
# The values being protected are short botanical measurements - "5.1", "3.5",
# "Iris-setosa" - stored one per database cell. The whole purpose of the
# dataset is documentation for research.
#
# 1. INTEGRITY IS THE REQUIREMENT, NOT ONLY SECRECY.
#    Research data that is silently wrong is worse than research data that is
#    missing. Plain CBC cannot tell the two apart: change one byte of the
#    ciphertext and "5.1" may decrypt to something else that is still a valid
#    measurement, and it will be plotted without complaint. The GCM tag turns
#    that into an error instead. This alone decides the choice.
#
# 2. THE VALUES ARE SHORT, SO OVERHEAD MATTERS.
#    GCM adds 28 bytes per value. Fernet adds about 70, and spends 8 of them
#    on a timestamp we do not want recorded. Across 250 encrypted cells that
#    is the difference between a compact table and one where the envelope is
#    several times bigger than the payload.
#
# 3. NO PADDING, SO NO PADDING ORACLE.
#    GCM works like a stream cipher. The attack that has repeatedly broken
#    CBC deployments does not exist here.
#
# 4. FULL AES-256.
#    Fernet splits the key and encrypts with AES-128. Not a weakness in
#    practice, but there is no reason to give up half the key length when the
#    alternative costs nothing.
#
# 5. A NEW NONCE PER VALUE HIDES WHICH VALUES ARE EQUAL.
#    Because every cell gets its own nonce, two flowers with the same petal
#    width produce completely different ciphertexts. A method that always
#    produced the same output for the same input would show which rows share
#    a value, and for a 50-row table that is enough to work out much of the
#    distribution without decrypting anything.
#
# Fernet would be the sensible second choice - it is also authenticated, and
# it is harder to misuse. Plain AES-CBC would not be acceptable for this data
# at all, because it cannot detect that something has been changed.
#
# THE COST, STATED HONESTLY: encrypted columns can no longer be filtered or
# sorted in SQL, because two equal measurements have different ciphertexts.
# The nature centre gives up WHERE and ORDER BY on the measurements in return
# for confidentiality at rest. That is the right trade here, because the table
# holds one species and is always read in full for plotting.
# ---------------------------------------------------------------------------

CHOSEN_METHOD = "gcm"


def encrypt(plaintext, key, method=CHOSEN_METHOD):
    """Encrypt one value with the chosen method."""
    if method not in ENCRYPT_METHODS:
        raise CryptoError("Unknown method: " + str(method))
    return ENCRYPT_METHODS[method](plaintext, key)


def decrypt(token, key, method=CHOSEN_METHOD):
    """Decrypt one value with the chosen method."""
    if method not in DECRYPT_METHODS:
        raise CryptoError("Unknown method: " + str(method))
    return DECRYPT_METHODS[method](token, key)
