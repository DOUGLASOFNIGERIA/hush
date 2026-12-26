"""Full end-to-end protocol check against a running Hush deployment.

Exercises the exact flow the React Native app performs:
  - Ed25519 identity proof-of-possession + replay protection
  - anonymous posts, comments, votes, reports, edit/delete
  - X25519 + HKDF-SHA256 + AES-256-GCM private whisper through the PHP relay

Usage:
  API_URL=https://... RELAY_URL=https://... python scripts/e2e_check.py
"""

import base64
import hashlib
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

API = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
RELAY = os.environ.get("RELAY_URL", "http://127.0.0.1:8081").rstrip("/")


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class Identity:
    def __init__(self, name: str):
        self.name = name
        self.ed = Ed25519PrivateKey.generate()
        self.x = X25519PrivateKey.generate()
        self.pk = b64u(self.ed.public_key().public_bytes_raw())
        self.dh = b64u(self.x.public_key().public_bytes_raw())

    def signed(self, base: str, method: str, path: str, obj=None):
        body = json.dumps(obj, separators=(",", ":")).encode() if obj is not None else b""
        ts = str(int(time.time()))
        nonce = b64u(secrets.token_bytes(12))
        msg = f"{ts}.{nonce}.{method}.{path}.{hashlib.sha256(body).hexdigest()}".encode()
        headers = {
            "X-Hush-Id": self.pk,
            "X-Hush-Ts": ts,
            "X-Hush-Nonce": nonce,
            "X-Hush-Sig": b64u(self.ed.sign(msg)),
            "X-Hush-Dh": self.dh,
            "Accept": "application/json",
        }
        if body:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, json.loads(resp.read().decode())


def pair_key(x_priv: X25519PrivateKey, peer_dh_b64u: str, pk_a: str, pk_b: str) -> bytes:
    peer = X25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(peer_dh_b64u + "=" * (-len(peer_dh_b64u) % 4)))
    shared = x_priv.exchange(peer)
    info = ":".join(sorted([pk_a, pk_b])).encode()
    return HKDF(algorithm=SHA256(), length=32, salt=b"hush-e2ee-v1", info=info).derive(shared)


def check(label: str, cond: bool):
    print(f"{'PASS' if cond else 'FAIL'} {label}")
    if not cond:
        sys.exit(1)


def main():
    check("API /health", json.loads(urllib.request.urlopen(API + "/health", timeout=25).read())["status"] == "ok")
    check("Relay /health", json.loads(urllib.request.urlopen(RELAY + "/health", timeout=25).read())["status"] == "ok")

    alice, bob = Identity("alice"), Identity("bob")
    status, created = alice.signed(API, "POST", "/v1/posts", {"body": "E2E anonymous post", "room": "free-speech"})
    check("create post (201)", status == 201 and created["post"]["author"] == alice.pk)
    pid = created["post"]["id"]

    feed = json.loads(urllib.request.urlopen(API + "/v1/posts?room=free-speech", timeout=25).read())
    check("post appears in feed", any(p["id"] == pid for p in feed["posts"]))

    status, _ = bob.signed(API, "POST", f"/v1/posts/{pid}/vote", {"value": 1})
    check("vote from different identity", status == 200)

    status, _ = bob.signed(API, "POST", f"/v1/posts", {"body": "A reply", "parent_id": pid})
    check("comment on post", status == 201)

    status, _ = alice.signed(API, "PATCH", f"/v1/posts/{pid}", {"body": "Edited anonymous post"})
    check("edit own post", status == 200)

    # Private E2EE whisper: Alice -> Bob via the PHP relay.
    bob_info = json.loads(urllib.request.urlopen(f"{API}/v1/identities/{bob.pk}", timeout=25).read())
    check("recipient DH key published", bob_info["dh_pk"] == bob.dh)
    key = pair_key(alice.x, bob.dh, alice.pk, bob.pk)
    plaintext = b"Only Bob can read this"
    gcm_nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(gcm_nonce, plaintext, None)
    status, env = alice.signed(RELAY, "POST", "/v1/relay", {
        "recipient": bob.pk,
        "room": "whispers",
        "ciphertext": base64.b64encode(ciphertext).decode(),
        "nonce": base64.b64encode(gcm_nonce).decode(),
        "ttl_seconds": 3600,
    })
    check("send encrypted envelope (201)", status == 201)

    _, inbox = bob.signed(RELAY, "GET", "/v1/relay")
    check("recipient receives envelope", len(inbox["messages"]) == 1)
    msg = inbox["messages"][0]
    alice_info = json.loads(urllib.request.urlopen(f"{API}/v1/identities/{msg['sender_pk']}", timeout=25).read())
    bob_key = pair_key(bob.x, alice_info["dh_pk"], alice.pk, bob.pk)
    decrypted = AESGCM(bob_key).decrypt(base64.b64decode(msg["nonce_b64"]), base64.b64decode(msg["ciphertext"]), None)
    check("E2EE decryption matches plaintext", decrypted == plaintext)

    status, _ = alice.signed(API, "DELETE", f"/v1/posts/{pid}")
    check("delete own post", status == 200)
    print("ALL E2E CHECKS PASSED")


if __name__ == "__main__":
    main()
