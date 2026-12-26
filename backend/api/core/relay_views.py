"""E2EE envelope relay endpoints (Python implementation of the PHP relay protocol).

Vercel's Python runtime hosts this alongside Django so both the API and the
encrypted relay are permanently available without a separate PHP host.
The PHP implementation in backend/relay remains the canonical PHP service for
Docker/VPS/Render deployments and shares the exact same Turso tables and
Ed25519 request-signing protocol.
"""

from __future__ import annotations

import base64
import json
import secrets
import time

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.auth import require_identity
from hush.crypto_utils import valid_b64u_bytes
from turso_client import get_db

MAX_TTL = 86400


def _err(status: int, code: str, detail: str = "") -> JsonResponse:
    return JsonResponse({"error": code, "detail": detail}, status=status)


def _json(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except Exception:
        return None


@csrf_exempt
@require_http_methods(["POST", "GET", "DELETE"])
@require_identity
def relay_collection(request):
    db = get_db()
    pk = request.hush_pk
    now = int(time.time())

    if request.method == "POST":
        data = _json(request)
        if data is None:
            return _err(400, "invalid_json")
        recipient = str(data.get("recipient", ""))
        room = str(data.get("room", "whispers"))
        ciphertext = str(data.get("ciphertext", ""))
        nonce_b64 = str(data.get("nonce", ""))
        try:
            ttl = int(data.get("ttl_seconds", 86400))
        except (TypeError, ValueError):
            return _err(400, "invalid_ttl")
        if ttl < 1 or ttl > MAX_TTL:
            return _err(400, "invalid_ttl")
        if recipient != "*":
            if not valid_b64u_bytes(recipient, 32):
                return _err(400, "invalid_recipient")
            if not db.one("SELECT pk FROM identities WHERE pk = ?", (recipient,)):
                return _err(404, "recipient_unknown")
        if not (1 <= len(room) <= 40) or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in room):
            return _err(400, "invalid_room")
        try:
            cipher_bytes = base64.b64decode(ciphertext, validate=True)
            gcm_nonce = base64.b64decode(nonce_b64, validate=True)
        except Exception:
            return _err(400, "invalid_ciphertext")
        if not (16 <= len(cipher_bytes) <= 16384):
            return _err(400, "invalid_ciphertext")
        if len(gcm_nonce) != 12:
            return _err(400, "invalid_nonce")
        msg_id = base64.urlsafe_b64encode(secrets.token_bytes(12)).rstrip(b"=").decode("ascii")
        expires = now + ttl
        db.execute(
            "INSERT INTO relay_messages (id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (msg_id, pk, recipient, room, ciphertext, nonce_b64, expires, now),
        )
        return JsonResponse({"id": msg_id, "expires_at": expires}, status=201)

    if request.method == "GET":
        room = request.GET.get("room")
        if room is not None:
            rows = db.rows(
                "SELECT id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, created_at, expires_at "
                "FROM relay_messages WHERE recipient_pk = '*' AND room_slug = ? AND consumed = 0 "
                "AND expires_at > ? AND created_at > ? ORDER BY created_at ASC LIMIT 50",
                (room, now, int(request.GET.get("since", "0") or 0)),
            )
        else:
            rows = db.rows(
                "SELECT id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, created_at, expires_at "
                "FROM relay_messages WHERE recipient_pk = ? AND consumed = 0 AND expires_at > ? "
                "ORDER BY created_at ASC LIMIT 50",
                (pk, now),
            )
            if rows:
                ids = [r["id"] for r in rows]
                placeholders = ",".join("?" for _ in ids)
                db.execute(
                    f"UPDATE relay_messages SET consumed = 1 WHERE id IN ({placeholders}) AND recipient_pk = ?",
                    (*ids, pk),
                )
        return JsonResponse({"messages": rows})

    return _err(405, "method_not_allowed")


@csrf_exempt
@require_http_methods(["DELETE"])
@require_identity
def relay_item(request, msg_id: str):
    if not (10 <= len(msg_id) <= 40) or not all(c.isalnum() or c in "-_" for c in msg_id):
        return _err(404, "message_not_found")
    res = get_db().execute(
        "UPDATE relay_messages SET consumed = 1, ciphertext = '' WHERE id = ? AND sender_pk = ?",
        (msg_id, request.hush_pk),
    )
    if res["rows_written"] == 0:
        return _err(404, "message_not_found")
    return JsonResponse({"deleted": True})
