"""Encryption for secrets held in the settings table.

The SMTP password is typed into an admin form and stored in the database. Kept
in plaintext it is readable by anyone who gets a database dump, a backup, or
read access to the SQLite file, and it was also being echoed into application
logs. Here it is encrypted with a key derived from SECRET_KEY, so a stolen
database file alone does not expose the mailbox.

This is not a vault: whoever can read the process environment can still
decrypt. It removes the database as a weak point, which is the realistic threat
for a shared host.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

PREFIX = 'enc:v1:'


def _fernet(secret_key):
    if not secret_key:
        return None
    # Derive a stable 32-byte key from the application secret.
    digest = hashlib.sha256(('humisense-settings:' + str(secret_key)).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(value, secret_key):
    """Encrypt a value for storage. Returns the input unchanged if unset."""
    if not value:
        return value
    if value.startswith(PREFIX):
        return value
    f = _fernet(secret_key)
    if f is None:
        return value
    return PREFIX + f.encrypt(value.encode()).decode()


def decrypt(value, secret_key):
    """Decrypt a stored value.

    Values written before this existed are plaintext and are returned as-is so
    that an existing mailbox keeps working until the operator re-saves it.
    """
    if not value or not value.startswith(PREFIX):
        return value
    f = _fernet(secret_key)
    if f is None:
        return ''
    try:
        return f.decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        # SECRET_KEY changed, so old ciphertext is unrecoverable.
        return ''


def is_encrypted(value):
    return bool(value) and value.startswith(PREFIX)
