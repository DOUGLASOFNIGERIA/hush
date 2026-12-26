"""Hush REST API — stateless, account-free, IP-free."""

from __future__ import annotations

import json
import secrets
import time

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.auth import require_identity
from turso_client import get_db

VERSION = "1.0.0"
ILLEGAL_REASONS = {"csam", "credible_threat", "doxxing"}
VALID_REASONS = ILLEGAL_REASONS | {"spam", "other"}


def _json(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _err(status: int, code: str, detail: str = "") -> JsonResponse:
    return JsonResponse({"error": code, "detail": detail}, status=status)


def _row_to_post(row: dict) -> dict:
    return {
        "id": row["id"],
        "room": row["room_slug"],
        "parent_id": row["parent_id"],
        "author": row["author_pk"],
        "body": row["body"],
        "created_at": row["created_at"],
        "edited_at": row["edited_at"],
        "score": row["score"],
        "reports": row["reports"],
        "comment_count": row.get("comment_count", 0),
        "mine": row.get("mine", False),
    }


@require_http_methods(["GET", "HEAD"])
def health(request):
    try:
        db = get_db()
        db.one("SELECT created_at FROM rooms LIMIT 1")
        return JsonResponse(
            {"status": "ok", "database": db.backend_name, "version": VERSION, "anonymous": True}
        )
    except Exception as exc:
        return _err(503, "database_unavailable", str(exc)[:200])


@require_http_methods(["GET"])
def config(request):
    db = get_db()
    rooms = db.rows("SELECT slug, title, description FROM rooms ORDER BY slug")
    return JsonResponse(
        {
            "version": VERSION,
            "rooms": rooms,
            "limits": {
                "post_max_chars": settings.HUSH_MAX_POST_CHARS,
                "comment_max_chars": settings.HUSH_MAX_COMMENT_CHARS,
                "min_post_interval_s": settings.HUSH_MIN_POST_INTERVAL_S,
                "writes_per_minute": settings.HUSH_MAX_WRITES_PER_WINDOW,
            },
            "privacy": {
                "accounts": False,
                "ip_logging": False,
                "analytics": False,
                "cookies": False,
                "e2ee_relay": True,
            },
            "relay_url": settings.HUSH_RELAY_URL,
        }
    )


@require_http_methods(["GET"])
def identity_info(request, pk: str):
    row = get_db().one("SELECT pk, dh_pk FROM identities WHERE pk = ?", (pk,))
    if row is None:
        return _err(404, "identity_not_found")
    return JsonResponse(row)


@require_http_methods(["GET"])
def list_posts(request):
    db = get_db()
    room = request.GET.get("room", "").strip()
    sort = request.GET.get("sort", "recent")
    try:
        limit = min(max(int(request.GET.get("limit", "20")), 1), 50)
    except ValueError:
        return _err(400, "invalid_limit")
    before = request.GET.get("before", "")
    caller = request.headers.get("X-Hush-Id", "") or None

    clauses = ["p.deleted = 0", "p.hidden = 0", "p.parent_id IS NULL"]
    params: list = []
    if room:
        clauses.append("p.room_slug = ?")
        params.append(room)
    if before.isdigit():
        clauses.append("p.created_at < ?")
        params.append(int(before))
    order = "p.score DESC, p.created_at DESC" if sort == "top" else "p.created_at DESC"

    sql = f"""
        SELECT p.id, p.room_slug, p.parent_id, p.author_pk, p.body, p.created_at,
               p.edited_at, p.score, p.reports,
               (SELECT COUNT(*) FROM posts c
                 WHERE c.parent_id = p.id AND c.deleted = 0 AND c.hidden = 0) AS comment_count
        FROM posts p
        WHERE {' AND '.join(clauses)}
        ORDER BY {order}
        LIMIT ?
    """
    rows = db.rows(sql, (*params, limit + 1))
    has_more = len(rows) > limit
    rows = rows[:limit]
    posts = []
    for row in rows:
        row["mine"] = bool(caller and row["author_pk"] == caller)
        posts.append(_row_to_post(row))
    next_before = rows[-1]["created_at"] if has_more and rows else None
    return JsonResponse({"posts": posts, "next_before": next_before})


@require_http_methods(["GET"])
def get_post(request, post_id: str):
    db = get_db()
    caller = request.headers.get("X-Hush-Id", "") or None
    post = db.one(
        """SELECT p.id, p.room_slug, p.parent_id, p.author_pk, p.body, p.created_at,
                  p.edited_at, p.score, p.reports, 0 AS comment_count
           FROM posts p WHERE p.id = ? AND p.deleted = 0 AND p.hidden = 0""",
        (post_id,),
    )
    if post is None:
        return _err(404, "post_not_found")
    post["mine"] = bool(caller and post["author_pk"] == caller)
    comments = db.rows(
        """SELECT c.id, c.room_slug, c.parent_id, c.author_pk, c.body, c.created_at,
                  c.edited_at, c.score, c.reports, 0 AS comment_count
           FROM posts c
           WHERE c.parent_id = ? AND c.deleted = 0 AND c.hidden = 0
           ORDER BY c.created_at ASC LIMIT 100""",
        (post_id,),
    )
    for c in comments:
        c["mine"] = bool(caller and c["author_pk"] == caller)
    return JsonResponse({"post": _row_to_post(post), "comments": [_row_to_post(c) for c in comments]})


@csrf_exempt
@require_http_methods(["POST"])
@require_identity
def create_post(request):
    data = _json(request)
    if data is None:
        return _err(400, "invalid_json")
    body = data.get("body", "")
    if not isinstance(body, str):
        return _err(400, "invalid_body")
    body = body.strip()
    parent_id = data.get("parent_id") or None
    max_chars = settings.HUSH_MAX_COMMENT_CHARS if parent_id else settings.HUSH_MAX_POST_CHARS
    if not body or len(body) > max_chars:
        return _err(400, "invalid_length", f"Body must be 1..{max_chars} characters")

    db = get_db()
    if parent_id:
        parent = db.one(
            "SELECT id, room_slug FROM posts WHERE id = ? AND deleted = 0 AND hidden = 0",
            (parent_id,),
        )
        if parent is None:
            return _err(404, "parent_not_found")
        room_slug = parent["room_slug"]
    else:
        room_slug = str(data.get("room", "free-speech")).strip()
        if not db.one("SELECT slug FROM rooms WHERE slug = ?", (room_slug,)):
            return _err(400, "unknown_room")

    now = int(time.time())
    last = db.one(
        "SELECT created_at FROM posts WHERE author_pk = ? ORDER BY created_at DESC LIMIT 1",
        (request.hush_pk,),
    )
    if last and now - last["created_at"] < settings.HUSH_MIN_POST_INTERVAL_S:
        return _err(429, "post_too_fast", "Wait a few seconds between posts")

    post_id = secrets.token_urlsafe(12)
    db.execute(
        """INSERT INTO posts (id, room_slug, parent_id, author_pk, body, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (post_id, room_slug, parent_id, request.hush_pk, body, now),
    )
    row = db.one("SELECT *, 0 AS comment_count FROM posts WHERE id = ?", (post_id,))
    row["mine"] = True
    return JsonResponse({"post": _row_to_post(row)}, status=201)


@csrf_exempt
@require_http_methods(["PATCH", "DELETE"])
@require_identity
def modify_post(request, post_id: str):
    db = get_db()
    post = db.one("SELECT * FROM posts WHERE id = ? AND deleted = 0", (post_id,))
    if post is None:
        return _err(404, "post_not_found")
    if post["author_pk"] != request.hush_pk:
        return _err(403, "not_author")

    if request.method == "DELETE":
        db.execute(
            "UPDATE posts SET deleted = 1, body = '' WHERE id = ?",
            (post_id,),
        )
        db.execute("DELETE FROM votes WHERE post_id = ?", (post_id,))
        return JsonResponse({"deleted": True})

    data = _json(request)
    if data is None:
        return _err(400, "invalid_json")
    body = data.get("body", "")
    max_chars = settings.HUSH_MAX_COMMENT_CHARS if post["parent_id"] else settings.HUSH_MAX_POST_CHARS
    if not isinstance(body, str) or not body.strip() or len(body.strip()) > max_chars:
        return _err(400, "invalid_length", f"Body must be 1..{max_chars} characters")
    db.execute(
        "UPDATE posts SET body = ?, edited_at = ? WHERE id = ?",
        (body.strip(), int(time.time()), post_id),
    )
    row = db.one("SELECT *, 0 AS comment_count FROM posts WHERE id = ?", (post_id,))
    row["mine"] = True
    return JsonResponse({"post": _row_to_post(row)})


@csrf_exempt
@require_http_methods(["POST"])
@require_identity
def vote_post(request, post_id: str):
    data = _json(request)
    if data is None:
        return _err(400, "invalid_json")
    value = data.get("value")
    if value not in (-1, 0, 1):
        return _err(400, "invalid_vote")
    db = get_db()
    post = db.one("SELECT id, author_pk FROM posts WHERE id = ? AND deleted = 0 AND hidden = 0", (post_id,))
    if post is None:
        return _err(404, "post_not_found")
    if post["author_pk"] == request.hush_pk:
        return _err(403, "self_vote")
    if value == 0:
        db.execute("DELETE FROM votes WHERE post_id = ? AND voter_pk = ?", (post_id, request.hush_pk))
    else:
        db.execute(
            """INSERT INTO votes (post_id, voter_pk, value, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(post_id, voter_pk) DO UPDATE SET value = excluded.value""",
            (post_id, request.hush_pk, value, int(time.time())),
        )
    score = db.one("SELECT COALESCE(SUM(value), 0) AS score FROM votes WHERE post_id = ?", (post_id,))["score"]
    db.execute("UPDATE posts SET score = ? WHERE id = ?", (score, post_id))
    return JsonResponse({"score": score})


@csrf_exempt
@require_http_methods(["POST"])
@require_identity
def report_post(request, post_id: str):
    data = _json(request)
    if data is None:
        return _err(400, "invalid_json")
    reason = str(data.get("reason", "other")).strip().lower()
    if reason not in VALID_REASONS:
        return _err(400, "invalid_reason")
    db = get_db()
    post = db.one("SELECT id FROM posts WHERE id = ? AND deleted = 0", (post_id,))
    if post is None:
        return _err(404, "post_not_found")
    res = db.execute(
        """INSERT OR IGNORE INTO reports (id, post_id, reporter_pk, reason, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (secrets.token_urlsafe(12), post_id, request.hush_pk, reason, int(time.time())),
    )
    if res["rows_written"]:
        db.execute("UPDATE posts SET reports = reports + 1 WHERE id = ?", (post_id,))
    threshold = 1 if reason in ILLEGAL_REASONS else 5
    row = db.one("SELECT reports FROM posts WHERE id = ?", (post_id,))
    hidden = False
    if row["reports"] >= threshold:
        db.execute("UPDATE posts SET hidden = 1 WHERE id = ?", (post_id,))
        db.execute(
            "INSERT INTO moderation_events (id, post_id, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (secrets.token_urlsafe(12), post_id, "auto_hide", reason, int(time.time())),
        )
        hidden = True
    # Never reveal the reporter to anyone.
    return JsonResponse({"reported": True, "hidden": hidden})


@require_http_methods(["GET"])
@require_identity
def my_posts(request):
    rows = get_db().rows(
        """SELECT p.id, p.room_slug, p.parent_id, p.author_pk, p.body, p.created_at,
                  p.edited_at, p.score, p.reports, 0 AS comment_count
           FROM posts p
           WHERE p.author_pk = ? AND p.deleted = 0 AND p.hidden = 0
           ORDER BY p.created_at DESC LIMIT 100""",
        (request.hush_pk,),
    )
    return JsonResponse({"posts": [_row_to_post({**r, "mine": True}) for r in rows]})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def posts_collection(request):
    return create_post(request) if request.method == "POST" else list_posts(request)


@csrf_exempt
@require_http_methods(["GET", "PATCH", "DELETE"])
def post_resource(request, post_id: str):
    if request.method == "GET":
        return get_post(request, post_id)
    return modify_post(request, post_id)
