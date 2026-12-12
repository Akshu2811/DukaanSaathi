"""Password hashing with the standard library's scrypt (approved decision 4).

Stored format: ``scrypt$<n>$<r>$<p>$<salt, base64>$<hash, base64>``. Each hash carries its own
cost, so raising the cost later never breaks existing passwords. Verification compares with
``hmac.compare_digest`` (constant time). Passwords and hashes are never logged or returned.
"""

import base64
import hashlib
import hmac
import secrets

R = 8
P = 1
SALT_BYTES = 16
KEY_BYTES = 32
MIN_LENGTH = 8
# Long inputs are refused before hashing, so a huge password can't be used to waste CPU.
MAX_LENGTH = 128


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # scrypt needs about 128 * n * r * p bytes of memory; allow twice that plus 1 MiB.
    maxmem = 2 * 128 * n * r * p + 1024 * 1024
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=maxmem, dklen=KEY_BYTES)


def hash_password(password: str, *, n: int) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    key = _derive(password, salt, n, R, P)
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    return f"scrypt${n}${R}${P}${b64(salt)}${b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(key)
        actual = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def password_problem(password: str) -> str | None:
    """Why a new password is refused, or None. Kept simple: length only (NIST SP 800-63B)."""
    if len(password) < MIN_LENGTH:
        return f"at least {MIN_LENGTH} characters"
    if len(password) > MAX_LENGTH:
        return f"at most {MAX_LENGTH} characters"
    if not password.strip():
        return "not only spaces"
    return None
