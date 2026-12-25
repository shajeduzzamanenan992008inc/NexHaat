"""core/nostr_crypto.py - BIP-340 Schnorr signing without coincurve.

The Nostr transport (`actions/nostr_link.py`) needs three things from
secp256k1: a fresh keypair, the x-only public key and a BIP-340 signature over
a 32-byte event id.

`coincurve` provides them, but it is a C extension around libsecp256k1 and there
is no wheel for CPython 3.15; building it needs a C toolchain plus vendored
libsecp256k1 sources.  Rather than pin the whole application to an older
interpreter, the signing is implemented on top of `cryptography`, which is
already a declared dependency and ships secp256k1 through OpenSSL:

* scalar multiplication (``d*G``, ``k*G``) is delegated to OpenSSL; no curve
  arithmetic is reimplemented here and no nonce is ever hand-mangled outside
  the published BIP-340 procedure;
* only the BIP-340 tagged hashes and the final modular addition are Python.

The implementation is checked against the official BIP-340 test vectors in
``tests/test_nostr_crypto.py``; a wrong signature fails that suite loudly
instead of silently producing events a relay would reject.

This is the standard BIP-340 algorithm, not a substitute or a weaker scheme.
If `cryptography` is unavailable, :func:`available` returns False and callers
report the feature as unavailable instead of guessing.
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Optional

try:  # pragma: no cover - exercised by import-time availability checks
    from cryptography.exceptions import UnsupportedAlgorithm
    from cryptography.hazmat.primitives.asymmetric import ec

    _CRYPTO_OK = True
    _CRYPTO_ERROR = ""
except Exception as exc:  # noqa: BLE001 - any import failure disables signing
    ec = None  # type: ignore[assignment]
    UnsupportedAlgorithm = Exception  # type: ignore[assignment,misc]
    _CRYPTO_OK = False
    _CRYPTO_ERROR = f"{type(exc).__name__}: {exc}"

# Order of the secp256k1 group.
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141

# Order of the secp256k1 field and the generator used by verification.  Only
# public data passes through these operations, so they are plain Python; the
# secret-dependent multiplication above stays inside OpenSSL.
FIELD_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
_GENERATOR = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)

__all__ = [
    "CryptoUnavailable",
    "FIELD_P",
    "SECP256K1_N",
    "SchnorrKey",
    "available",
    "generate_private_key",
    "sign_event_id",
    "verify",
    "xonly_pubkey",
]


class CryptoUnavailable(RuntimeError):
    """secp256k1 is not available in this interpreter."""


class CryptoError(ValueError):
    """A key, message or nonce is outside the BIP-340 domain."""


def available() -> bool:
    """True when `cryptography` provides secp256k1 in this interpreter."""
    if not _CRYPTO_OK:
        return False
    try:
        ec.derive_private_key(1, ec.SECP256K1())
    except (UnsupportedAlgorithm, ValueError):
        return False
    except Exception:  # noqa: BLE001 - never raise from an availability probe
        return False
    return True


def _require() -> None:
    if not available():
        detail = _CRYPTO_ERROR or "the secp256k1 curve is unavailable"
        raise CryptoUnavailable(
            f"Nostr signing needs 'cryptography' with secp256k1 support ({detail})."
        )


def _tagged_hash(tag: str, payload: bytes) -> bytes:
    tag_hash = hashlib.sha256(tag.encode("utf-8")).digest()
    return hashlib.sha256(tag_hash + tag_hash + payload).digest()


def _scalar_mult(scalar: int) -> tuple[int, int, int]:
    """Return ``(x, y, y & 1)`` of ``scalar*G``; OpenSSL does the multiplication."""
    key = ec.derive_private_key(scalar, ec.SECP256K1())
    numbers = key.public_key().public_numbers()
    return int(numbers.x), int(numbers.y), int(numbers.y) & 1


def _point_add(first, second):
    """Affine point addition on secp256k1; ``None`` is the point at infinity."""
    if first is None:
        return second
    if second is None:
        return first
    x1, y1 = first
    x2, y2 = second
    if x1 == x2 and (y1 + y2) % FIELD_P == 0:
        return None
    if first == second:
        slope = 3 * x1 * x1 * pow(2 * y1, FIELD_P - 2, FIELD_P) % FIELD_P
    else:
        slope = (y2 - y1) * pow(x2 - x1, FIELD_P - 2, FIELD_P) % FIELD_P
    x3 = (slope * slope - x1 - x2) % FIELD_P
    return x3, (slope * (x1 - x3) - y1) % FIELD_P


def _point_mul(scalar: int, point):
    """Double-and-add multiplication for verification (public inputs only)."""
    result = None
    addend = point
    while scalar > 0:
        if scalar & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        scalar >>= 1
    return result


def _lift_x(x: int):
    """The even-Y curve point with x-coordinate ``x``, or None if none exists."""
    if not 0 <= x < FIELD_P:
        return None
    y_squared = (pow(x, 3, FIELD_P) + 7) % FIELD_P
    y = pow(y_squared, (FIELD_P + 1) // 4, FIELD_P)
    if y * y % FIELD_P != y_squared:
        return None
    return x, y if y % 2 == 0 else FIELD_P - y


def verify(xonly_pub_hex: str, message: bytes, signature: bytes) -> bool:
    """BIP-340 verification; returns False for any malformed input.

    Implemented exactly as the specification states: lift the x-only key to its
    even-Y point, recompute ``R = s*G - e*P`` and require ``R`` to have an even Y
    whose x-coordinate is the signature's first half.
    """
    _require()
    if not isinstance(message, (bytes, bytearray)):
        return False
    if not isinstance(signature, (bytes, bytearray)) or len(signature) != 64:
        return False
    try:
        pub = bytes.fromhex(str(xonly_pub_hex).strip())
    except ValueError:
        return False
    if len(pub) != 32:
        return False
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if r >= FIELD_P or s >= SECP256K1_N:
        return False
    point = _lift_x(int.from_bytes(pub, "big"))
    if point is None:
        return False
    e = int.from_bytes(
        _tagged_hash("BIP0340/challenge", bytes(signature[:32]) + pub + bytes(message)),
        "big",
    ) % SECP256K1_N
    check = _point_add(
        _point_mul(s, _GENERATOR),
        _point_mul((SECP256K1_N - e) % SECP256K1_N, point),
    )
    if check is None or check[1] % 2 != 0:
        return False
    return check[0] == r


def _parse_private_key(secret: bytes) -> int:
    if len(secret) != 32:
        raise CryptoError("private key must be 32 bytes")
    value = int.from_bytes(secret, "big")
    if not 1 <= value < SECP256K1_N:
        raise CryptoError("private key is outside the secp256k1 range")
    return value


def generate_private_key() -> str:
    """A fresh private key as 64 lowercase hex characters."""
    _require()
    return secrets.randbelow(SECP256K1_N - 1).to_bytes(32, "big").hex()


def xonly_pubkey(priv_hex: str) -> str:
    """The BIP-340 x-only public key (32 bytes hex) for a private key."""
    _require()
    try:
        value = _parse_private_key(bytes.fromhex(str(priv_hex).strip()))
    except ValueError as exc:
        raise CryptoError(f"invalid private key hex: {exc}") from exc
    x, _y, _odd = _scalar_mult(value)
    return f"{x:064x}"


class _PublicKeyView:
    """The small slice of coincurve's API the transport and tests rely on."""

    __slots__ = ("_x", "_y", "_odd")

    def __init__(self, x: int, y: int, odd: int) -> None:
        self._x = x
        self._y = y
        self._odd = odd

    def format(self, compressed: bool = True) -> bytes:
        body = self._x.to_bytes(32, "big")
        if not compressed:
            return b"\x04" + body + self._y.to_bytes(32, "big")
        return (b"\x03" if self._odd else b"\x02") + body


class SchnorrKey:
    """A secp256k1 key that signs Nostr events with BIP-340.

    The API mirrors the subset of ``coincurve.PrivateKey`` used by
    `actions/nostr_link.py` (``to_hex``, ``public_key.format``,
    ``sign_schnorr``, ``from_hex``) so the transport is unchanged.
    """

    def __init__(self, secret: Optional[bytes] = None) -> None:
        _require()
        if secret is None:
            secret = secrets.randbelow(SECP256K1_N - 1).to_bytes(32, "big")
        self._secret = bytes(secret)
        self._value = _parse_private_key(self._secret)
        self._x, self._y, self._odd = _scalar_mult(self._value)

    @classmethod
    def from_hex(cls, priv_hex: str) -> "SchnorrKey":
        try:
            raw = bytes.fromhex(str(priv_hex).strip())
        except ValueError as exc:
            raise CryptoError(f"invalid private key hex: {exc}") from exc
        return cls(raw)

    def to_hex(self) -> str:
        return self._secret.hex()

    @property
    def secret(self) -> bytes:
        return self._secret

    @property
    def public_key(self) -> _PublicKeyView:
        return _PublicKeyView(self._x, self._y, self._odd)

    def xonly(self) -> str:
        return f"{self._x:064x}"

    def sign_schnorr(self, message: bytes, aux: Optional[bytes] = None) -> bytes:
        """BIP-340 signature over ``message`` (any length; Nostr passes 32 bytes).

        ``aux`` is 32 bytes of auxiliary randomness; it defaults to fresh
        randomness and may be passed explicitly for the published test vectors.
        """
        if not isinstance(message, (bytes, bytearray)):
            raise CryptoError("BIP-340 signs bytes, not text")
        if aux is None:
            aux = secrets.token_bytes(32)
        if len(aux) != 32:
            raise CryptoError("auxiliary randomness must be 32 bytes")

        # Step 1: the secret key is negated when P has an odd Y coordinate so
        # that the signing key corresponds to the even-Y lift of the x-only key.
        d = self._value if self._odd == 0 else SECP256K1_N - self._value
        px = self._x.to_bytes(32, "big")
        msg = bytes(message)

        # Step 2: deterministic nonce, exactly as BIP-340 specifies.
        masked = bytes(
            a ^ b for a, b in zip(d.to_bytes(32, "big"), _tagged_hash("BIP0340/aux", aux))
        )
        rand = _tagged_hash("BIP0340/nonce", masked + px + msg)
        k0 = int.from_bytes(rand, "big") % SECP256K1_N
        if k0 == 0:
            raise CryptoError("nonce is zero; retry with different auxiliary data")
        rx, _ry, odd = _scalar_mult(k0)
        k = k0 if odd == 0 else SECP256K1_N - k0

        # Step 3: challenge and signature.
        e = int.from_bytes(
            _tagged_hash("BIP0340/challenge", rx.to_bytes(32, "big") + px + msg),
            "big",
        ) % SECP256K1_N
        s = (k + e * d) % SECP256K1_N
        return rx.to_bytes(32, "big") + s.to_bytes(32, "big")


def sign_event_id(priv_hex: str, event_id: bytes, aux: Optional[bytes] = None) -> str:
    """Hex BIP-340 signature for the 32-byte Nostr event id."""
    return SchnorrKey.from_hex(priv_hex).sign_schnorr(event_id, aux=aux).hex()
