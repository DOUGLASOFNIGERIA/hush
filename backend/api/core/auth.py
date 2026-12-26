"""Anonymous Ed25519 proof-of-possession authentication.

The server never stores private keys, accounts, emails, or IP addresses.
Every state-changing request must be signed over:
    <timestamp>.<nonce>.<METHOD>.<full_path>.<sha256(body)>
"""

from __future__ import annotations

import hashlib
import time
from functools import wraps

from django.conf import settings
from django.http import JsonResponse

from hush.crypto_utils import b64u_decode, valid_b64u_bytes, verify_signature
from turso_client import get_db

MAX_CLOCK_SKEW = 300  # 5 minutes
MAX_BODY_BYTES = 64 * 1024


def _error(status: int, code: str, detail: str = "") -> JsonResponse:
    return JsonResponse({"error": code, "detail": detail}, status=status)


def authenticate(request) -> tuple[str | None, JsonResponse | None]:
    pk = request.headers.get("X-Hush-Id", "")
    ts_str = request.headers.get("X-Hush-Ts", "")
    nonce = request.headers.get("X-Hush-Nonce", "")
    sig = request.headers.get("X-Hush-Sig", "")
    dh_pk = request.headers.get("X-Hush-Dh", "")

    if not (pk and ts_str and nonce and sig):
        return None, _error(401, "identity_required", "Signed anonymous identity headers are required")

    try:
        ts = int(ts_str)
    except ValueError:
        return None, _error(401, "invalid_timestamp")

    now = int(time.time())
    if abs(now - ts) > MAX_CLOCK_SKEW:
        return None, _error(401, "stale_request", "Timestamp outside the 5-minute window")

    if not valid_b64u_bytes(pk, 32):
        return None, _error(401, "invalid_identity")
    if not (8 <= len(nonce) <= 64):
        return None, _error(401, "invalid_nonce")
    if not valid_b64u_bytes(sig, 64):
        return None, _error(401, "invalid_signature")
    if dh_pk and not valid_b64u_bytes(dh_pk, 32):
        return None, _error(401, "invalid_dh_key")

    body = request.body
    if len(body) > MAX_BODY_BYTES:
        return None, _error(413, "body_too_large")

    full_path = request.get_full_path()
    if not verify_signature(pk, sig, ts_str, nonce, request.method, full_path, body):
        return None, _error(401, "invalid_signature")

    # Pseudonymous rate-limit bucket: derived from the public key only.
    bucket = hashlib.sha256(f"hush-write:{pk}:{now // 3600}".encode()).hexdigest()[:24]
    window = settings.HUSH_WINDOW_SECONDS
    window_start = now - window
    db = get_db()
    results = db.pipeline(
        [
            ("INSERT OR IGNORE INTO nonces (pk, nonce, ts) VALUES (?, ?, ?)", (pk, nonce, ts)),
            (
                "INSERT INTO rate_limits (bucket, window_start, count) VALUES (?, ?, 1) "
                "ON CONFLICT(bucket) DO UPDATE SET "
                "count = CASE WHEN rate_limits.window_start < ? THEN 1 ELSE rate_limits.count + 1 END, "
                "window_start = CASE WHEN rate_limits.window_start < ? THEN ? ELSE rate_limits.window_start END",
                (bucket, now, window_start, window_start, now),
            ),
            ("SELECT count FROM rate_limits WHERE bucket = ?", (bucket,)),
            (
                "INSERT INTO identities (pk, dh_pk, first_seen, last_seen) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(pk) DO UPDATE SET "
                "dh_pk = CASE WHEN excluded.dh_pk != '' THEN excluded.dh_pk ELSE identities.dh_pk END, "
                "last_seen = excluded.last_seen",
                (pk, dh_pk, now, now),
            ),
        ]
    )
    if results[0]["rows_written"] == 0:
        return None, _error(401, "replayed_nonce")
    count = results[2]["rows"][0]["count"] if results[2]["rows"] else 0
    if count > settings.HUSH_MAX_WRITES_PER_WINDOW:
        return None, _error(429, "rate_limited", "Slow down a little")

    # Opportunistic cleanup of expired nonces and old buckets.
    if now % 100 == 0:
        db.pipeline(
            [
                ("DELETE FROM nonces WHERE ts < ?", (now - MAX_CLOCK_SKEW - 300,)),
                ("DELETE FROM rate_limits WHERE window_start < ?", (now - 86400,)),
            ]
        )
    return pk, None


def require_identity(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        pk, err = authenticate(request)
        if err is not None:
            return err
        request.hush_pk = pk
        return view_func(request, *args, **kwargs)

    return wrapped
