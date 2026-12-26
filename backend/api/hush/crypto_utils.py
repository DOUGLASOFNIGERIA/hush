"""Ed25519 identity verification — shared protocol with the PHP relay and RN app."""

import base64
import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def canonical_message(ts: str, nonce: str, method: str, full_path: str, body: bytes) -> bytes:
    body_hash = hashlib.sha256(body).hexdigest()
    return f"{ts}.{nonce}.{method}.{full_path}.{body_hash}".encode("utf-8")


def verify_signature(
    pk_b64u: str, sig_b64u: str, ts: str, nonce: str, method: str, full_path: str, body: bytes
) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(b64u_decode(pk_b64u))
        signature = b64u_decode(sig_b64u)
        if len(signature) != 64:
            return False
        pub.verify(signature, canonical_message(ts, nonce, method, full_path, body))
        return True
    except Exception:
        return False


def valid_b64u_bytes(text: str, expected_len: int) -> bool:
    try:
        return len(b64u_decode(text)) == expected_len
    except Exception:
        return False
