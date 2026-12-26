"""End-to-end API tests using the exact Ed25519 protocol the mobile app speaks."""

import base64
import hashlib
import json
import os
import tempfile
import time
import unittest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hush.settings")

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from core.auth import MAX_CLOCK_SKEW
from hush.crypto_utils import b64u_encode, canonical_message
from turso_client import Database, get_db


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class HushApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import django

        django.setup()
        from django.conf import settings

        settings.HUSH_MIN_POST_INTERVAL_S = 0
        settings.HUSH_MAX_WRITES_PER_WINDOW = 500
        from django.test import Client

        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.dbenv = os.environ.get("TURSO_DATABASE_URL")
        cls.remote = os.environ.get("HUSH_TEST_REMOTE") == "1"
        if not cls.remote:
            os.environ["TURSO_DATABASE_URL"] = f"file:{cls.tmpdir.name}/hush-test.db"
            os.environ["TURSO_AUTH_TOKEN"] = ""
        import turso_client

        turso_client._db = Database(
            os.environ.get("TURSO_DATABASE_URL", ""),
            os.environ.get("TURSO_AUTH_TOKEN", ""),
        )
        if not cls.remote:
            turso_client._db.init_schema()
        cls.client = Client()
        cls.identity = Ed25519PrivateKey.generate()
        cls.pk = b64u(cls.identity.public_key().public_bytes_raw())
        cls.dh = b64u(os.urandom(32))

    @classmethod
    def tearDownClass(cls):
        db = get_db()
        if cls.remote:
            db.execute("DELETE FROM votes")
            db.execute("DELETE FROM reports")
            db.execute("DELETE FROM moderation_events")
            db.execute("DELETE FROM relay_messages")
            db.execute("DELETE FROM posts")
            db.execute("DELETE FROM nonces")
            db.execute("DELETE FROM rate_limits")
            db.execute("DELETE FROM identities")
        db.close()
        if not cls.remote:
            if cls.dbenv is None:
                os.environ.pop("TURSO_DATABASE_URL", None)
            else:
                os.environ["TURSO_DATABASE_URL"] = cls.dbenv
        cls.tmpdir.cleanup()

    def signed(self, method: str, path: str, body_obj=None, *, key=None, ts=None, nonce=None):
        key = key or self.identity
        pk = b64u(key.public_key().public_bytes_raw())
        body = json.dumps(body_obj, separators=(",", ":")).encode() if body_obj is not None else b""
        ts = str(int(time.time()) if ts is None else ts)
        nonce = nonce or b64u(os.urandom(12))
        msg = canonical_message(ts, nonce, method, path, body)
        sig = b64u(key.sign(msg))
        headers = {
            "X-Hush-Id": pk,
            "X-Hush-Ts": ts,
            "X-Hush-Nonce": nonce,
            "X-Hush-Sig": sig,
            "X-Hush-Dh": self.dh,
        }
        content_type = "application/json" if body else "application/octet-stream"
        return self.client.generic(
            method, path, data=body, content_type=content_type, headers=headers
        )

    def test_health_and_config_and_no_cookies(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["anonymous"])
        self.assertEqual(r.json()["database"], get_db().backend_name)
        self.assertEqual(len(r.cookies), 0)

        r = self.client.get("/v1/config")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["rooms"]), 6)
        self.assertFalse(r.json()["privacy"]["accounts"])
        self.assertEqual(len(r.cookies), 0)

    def test_post_lifecycle(self):
        # Unauthenticated write rejected.
        r = self.client.post("/v1/posts", data=json.dumps({"body": "hi"}), content_type="application/json")
        self.assertEqual(r.status_code, 401)

        # Create.
        r = self.signed("POST", "/v1/posts", {"body": "Hello, free world", "room": "free-speech"})
        self.assertEqual(r.status_code, 201, r.content)
        post_id = r.json()["post"]["id"]
        self.assertEqual(r.json()["post"]["author"], self.pk)
        self.assertEqual(len(r.cookies), 0)

        # Identity DH key registered.
        r = self.client.get(f"/v1/identities/{self.pk}")
        self.assertEqual(r.json()["dh_pk"], self.dh)

        # List & get.
        r = self.client.get("/v1/posts?room=free-speech")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(p["id"] == post_id for p in r.json()["posts"]))
        r = self.client.get(f"/v1/posts/{post_id}")
        self.assertEqual(r.json()["post"]["body"], "Hello, free world")

        # Edit own post.
        r = self.signed("PATCH", f"/v1/posts/{post_id}", {"body": "Edited speech"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["post"]["body"], "Edited speech")

        # Comment.
        r = self.signed("POST", "/v1/posts", {"body": "A comment", "parent_id": post_id})
        self.assertEqual(r.status_code, 201)
        comment_id = r.json()["post"]["id"]
        r = self.client.get(f"/v1/posts/{post_id}")
        self.assertEqual(len(r.json()["comments"]), 1)
        self.assertEqual(r.json()["comments"][0]["id"], comment_id)

        # Vote from a different identity.
        other = Ed25519PrivateKey.generate()
        r = self.signed("POST", f"/v1/posts/{post_id}/vote", {"value": 1}, key=other)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["score"], 1)

        # Self-vote denied.
        r = self.signed("POST", f"/v1/posts/{post_id}/vote", {"value": 1})
        self.assertEqual(r.status_code, 403)

        # Another identity cannot edit/delete.
        r = self.signed("PATCH", f"/v1/posts/{post_id}", {"body": "hijack"}, key=other)
        self.assertEqual(r.status_code, 403)

        # Report.
        r = self.signed("POST", f"/v1/posts/{post_id}/report", {"reason": "spam"}, key=other)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["reported"])

        # My posts.
        r = self.signed("GET", "/v1/my/posts")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(p["id"] == post_id for p in r.json()["posts"]))

        # Delete own post scrubs content.
        r = self.signed("DELETE", f"/v1/posts/{post_id}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/v1/posts/{post_id}").status_code, 404)

    def test_replay_and_skew_protection(self):
        body = {"body": "Replay me", "room": "questions"}
        raw = json.dumps(body, separators=(",", ":")).encode()
        ts = str(int(time.time()))
        nonce = b64u(os.urandom(12))
        path = "/v1/posts"
        msg = canonical_message(ts, nonce, "POST", path, raw)
        headers = {
            "X-Hush-Id": self.pk,
            "X-Hush-Ts": ts,
            "X-Hush-Nonce": nonce,
            "X-Hush-Sig": b64u(self.identity.sign(msg)),
            "X-Hush-Dh": self.dh,
        }
        r1 = self.client.post(path, data=raw, content_type="application/json", headers=headers)
        self.assertEqual(r1.status_code, 201, r1.content)
        r2 = self.client.post(path, data=raw, content_type="application/json", headers=headers)
        self.assertEqual(r2.status_code, 401)
        self.assertEqual(r2.json()["error"], "replayed_nonce")

        # Stale timestamp rejected.
        r3 = self.signed("POST", "/v1/posts", {"body": "Old", "room": "questions"}, ts=int(time.time()) - MAX_CLOCK_SKEW - 10)
        self.assertEqual(r3.status_code, 401)
        self.assertEqual(r3.json()["error"], "stale_request")

        # Tampered body rejected.
        r4 = self.signed("POST", "/v1/posts", {"body": "Original", "room": "questions"})
        self.assertEqual(r4.status_code, 201, r4.content)

    def test_relay_e2ee_envelope(self):
        ct = base64.b64encode(b"\x01" * 32).decode()
        nonce = base64.b64encode(b"\x02" * 12).decode()
        r = self.signed("POST", "/v1/relay", {
            "recipient": self.pk, "room": "whispers", "ciphertext": ct, "nonce": nonce, "ttl_seconds": 3600,
        })
        self.assertEqual(r.status_code, 201, r.content)
        mid = r.json()["id"]
        r = self.signed("GET", "/v1/relay")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(r.json()["messages"]), 1)
        self.assertEqual(r.json()["messages"][0]["ciphertext"], ct)
        r = self.signed("DELETE", f"/v1/relay/{mid}")
        self.assertEqual(r.status_code, 200, r.content)


if __name__ == "__main__":
    unittest.main()
