"""Passwords, invitation codes and the session secret.

Passwords are never stored. We store an Argon2 *hash*: a one-way
fingerprint. To check a password, we hash what the user typed and compare.
Even with a copy of the database, nobody can read the passwords back.
"""

import os
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.storage import PROJECT_DIR

# Argon2id with the library's recommended settings: deliberately slow
# (~50 ms) so that guessing millions of passwords is impractical.
_hasher = PasswordHasher()

# Hash of a random password, used when the username doesn't exist (below).
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    # The salt (random data making two identical passwords hash differently)
    # and the settings are stored inside the hash string itself.
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """True if `password` matches the hash.

    With password_hash=None (unknown username) we still run a full check
    against a dummy hash. Otherwise "unknown user" would answer faster than
    "wrong password", and the delay would reveal which usernames exist.
    """
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except (VerificationError, InvalidHashError):
        return False


# No 0/O, 1/I/L: codes are read aloud and typed on phones.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_invitation_code() -> str:
    """Random code like "K7P2-XQ9M" (8 characters: ~40 bits of randomness).

    `secrets` (not `random`) is the module meant for security: its values
    can't be predicted from previous ones.
    """
    chars = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    return f"{chars[:4]}-{chars[4:]}"


def normalize_invitation_code(code: str) -> str:
    """Accept "k7p2xq9m", " K7P2-XQ9M ", "k7p2 xq9m"... as the same code."""
    chars = "".join(c for c in code.upper() if c.isalnum())
    return f"{chars[:4]}-{chars[4:]}" if len(chars) == 8 else chars


def get_session_secret() -> str:
    """Key used to sign the session cookie.

    A signed cookie can be read by the browser but not modified: changing
    the user id inside would break the signature. Whoever knows this key can
    forge sessions, so it must stay secret.

    In production, set the SESSION_SECRET environment variable. In
    development, a random key is created once in data/ (never committed),
    so that sessions survive server restarts.
    """
    secret = os.getenv("SESSION_SECRET")
    if secret:
        return secret

    path = PROJECT_DIR / "data" / ".session_secret"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(48))
        path.chmod(0o600)  # Readable by the owner only.
    return path.read_text().strip()
