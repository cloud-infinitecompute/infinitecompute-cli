"""Signed receipts: check the X-IC-Receipt header of a model API answer.

A receipt is a compact JWS (EdDSA over Ed25519, RFC 8037) made by the model API's gateway.
The keys it can be signed with are a JWK set at KEYS_URL; a key's `kid` is its RFC 7638
thumbprint. The receipt never says whom to trust: only a key from that set counts.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

HEADER = "X-IC-Receipt"
KEYS_URL = "https://api.infinitecompute.ai/.well-known/ic-receipt-keys.json"
MAX_RECEIPT = 16_384  # characters; a real one is about 500

PROVES = (
    "This is Infinite Compute's signed statement of which site served the request, "
    "and it hasn't been changed since it was signed."
)
# With --keys, ic can't know whose keys they are.
PROVES_WITH_YOUR_KEYS = (
    "If the keys you gave are Infinite Compute's, this is its signed statement of which site served "
    "the request, and it hasn't been changed since it was signed."
)
DOES_NOT_PROVE = (
    "It isn't independent proof that the statement is true, and it says nothing about the content of "
    "the answer. For a stream it's made when the answer starts, so it doesn't say how the answer ended."
)

# What a version 1 receipt says, and the type of each value.
CLAIMS = {
    "id": str,
    "iat": int,
    "model": str,
    "site": str,
    "country": str,
    "owner": str,
    "gateway": str,
    "stored": bool,
}


class BadReceipt(ValueError):
    """The receipt can't be trusted. The message never quotes the receipt."""


class BadKeys(ValueError):
    """The key set can't be used, so nothing was checked."""


class NoReceipt(ValueError):
    """The saved response has no receipt."""


class NotAResponse(ValueError):
    """The text isn't what `curl -i` saves."""


@dataclass(frozen=True)
class Verified:
    claims: dict[str, Any]
    kid: str


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    """Strict: only the one spelling _b64() produces, so a changed receipt never passes."""
    data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if _b64(data) != text:
        raise ValueError("not canonical base64url")
    return data


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a name appears twice")
    return out


def _object(raw: str | bytes) -> dict[str, Any]:
    """A JSON object in which no name appears twice."""
    try:
        value = json.loads(raw, object_pairs_hook=_unique)
    except RecursionError:
        raise ValueError("nested too deeply") from None
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def thumbprint(x: str) -> str:
    """RFC 7638, for an Ed25519 public key."""
    return _b64(hashlib.sha256(f'{{"crv":"Ed25519","kty":"OKP","x":"{x}"}}'.encode()).digest())


def signature_ok(public_key: bytes, signature: bytes, message: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


def parse_keys(raw: str | bytes) -> list[dict[str, Any]]:
    try:
        keys = _object(raw).get("keys")
    except ValueError:
        raise BadKeys("the key set isn't a JSON object, or a name appears twice in it") from None
    if not isinstance(keys, list) or not all(isinstance(k, dict) for k in keys):
        raise BadKeys('the key set has no list of "keys"')
    return keys


def _public_key(keys: list[dict[str, Any]], kid: str) -> bytes:
    found = [k for k in keys if k.get("kid") == kid]
    if not found:
        raise BadReceipt("it's signed with a key that isn't in the key set")
    if len(found) > 1:
        raise BadKeys("the key set lists the same key id more than once")
    key = found[0]
    if (key.get("kty"), key.get("crv")) != ("OKP", "Ed25519"):
        raise BadReceipt("the key it names has the wrong type: only Ed25519 keys sign receipts")
    if key.get("alg", "EdDSA") != "EdDSA" or key.get("use", "sig") != "sig":
        raise BadReceipt("the key it names isn't for signing receipts")
    try:
        public = _unb64(key["x"])
    except (KeyError, TypeError, ValueError):
        public = b""
    if len(public) != 32:
        raise BadKeys("the key set holds a broken key")
    if thumbprint(key["x"]) != kid:
        raise BadKeys("a key in the key set doesn't match its key id")
    return public


def verify(receipt: str, keys: list[dict[str, Any]]) -> Verified:
    """The contents of a genuine receipt. Raises BadReceipt or BadKeys for anything else."""
    if len(receipt) > MAX_RECEIPT:
        raise BadReceipt("it's too long to be a receipt")
    if not receipt.isascii():
        raise BadReceipt("it holds characters a receipt never has")
    parts = receipt.split(".")
    if len(parts) != 3:
        raise BadReceipt("a receipt has exactly three parts, separated by dots")
    head, payload, sig = parts
    try:
        header = _object(_unb64(head))
    except ValueError:
        raise BadReceipt("its header can't be read") from None
    algorithm = header.get("alg")
    if algorithm is None:
        raise BadReceipt("it names no signature algorithm")
    if not isinstance(algorithm, str) or algorithm.lower() == "none":
        raise BadReceipt("it isn't signed")
    if algorithm != "EdDSA":
        raise BadReceipt("it uses the wrong signature algorithm: receipts use EdDSA")
    if "crit" in header:
        raise BadReceipt("its header asks for something this version of ic doesn't know")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise BadReceipt("it doesn't name the key that signed it")
    public = _public_key(keys, kid)
    try:
        signature = _unb64(sig)
    except ValueError:
        raise BadReceipt("its signature can't be read") from None
    if len(signature) != 64 or not signature_ok(public, signature, f"{head}.{payload}".encode()):
        raise BadReceipt("the signature doesn't match: it was changed, or somebody else made it")

    # Signed by us from here on, so what's left is a receipt this version can't explain.
    try:
        claims = _object(_unb64(payload))
    except ValueError:
        raise BadReceipt("its contents can't be read") from None
    if type(claims.get("v")) is not int or claims["v"] != 1:
        raise BadReceipt("it's a version this ic doesn't know: update ic")
    if any(type(claims.get(name)) is not kind for name, kind in CLAIMS.items()):
        raise BadReceipt("something it must say is missing or has the wrong form")
    if claims["owner"] not in ("own", "partner"):
        raise BadReceipt("it doesn't say who runs the site in a way this ic knows")
    return Verified(claims, kid)


def from_text(text: str) -> str:
    """The receipt itself, from the bare value or the whole header line."""
    text = text.strip()
    name, colon, value = text.partition(":")
    return value.strip() if colon and name.lower() == HEADER.lower() else text


def _is_interim(status_line: str) -> bool:
    """A header block that another one follows: 1xx, a redirect, a proxy's own answer."""
    m = re.match(r"HTTP/[\d.]+ (\d{3}) ?(.*)", status_line)
    return bool(m) and (m[1][0] in "13" or m[1] == "407" or m[2].lower() == "connection established")


def from_response(text: str) -> str:
    """The receipt in what `curl -i` saved. Only the final response's headers count, never the body."""
    rest = text.replace("\r\n", "\n")
    while True:
        if not rest.startswith("HTTP/"):
            raise NotAResponse("that isn't a response saved with curl -i: it doesn't start with HTTP/")
        block, _, rest = rest.partition("\n\n")
        lines = block.split("\n")
        if not (_is_interim(lines[0]) and rest.startswith("HTTP/")):
            break
    found = [
        value.strip()
        for name, colon, value in (line.partition(":") for line in lines[1:])
        if colon and name.lower() == HEADER.lower()
    ]
    if not found:
        raise NoReceipt(
            f"the response has no {HEADER} header. Only successful model answers carry one, "
            "and only when receipts are turned on"
        )
    if len(found) > 1:
        raise BadReceipt(f"the response has more than one {HEADER} header")
    return found[0]
