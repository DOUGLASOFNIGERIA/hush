"""Turso (libsql) database client.

Remote mode speaks the Hrana v2-over-HTTP pipeline protocol used by Turso:
    POST <TURSO_DATABASE_URL>/v2/pipeline
    Authorization: Bearer <TURSO_AUTH_TOKEN>

Local mode uses stdlib sqlite3 against a libsql-compatible file, with the
exact same SQL and the exact same result shape. This lets the whole stack be
developed and tested offline, then pointed at a managed Turso database with
two environment variables and zero code changes.
"""

from __future__ import annotations

import base64
import http.client
import json
import socket
import ssl
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterable, Sequence

DEFAULT_TIMEOUT = 15


def encode_value(value: Any) -> dict[str, str]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": str(value)}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"type": "blob", "value": base64.b64encode(bytes(value)).decode("ascii")}
    return {"type": "text", "value": str(value)}


def decode_value(value: dict[str, Any]) -> Any:
    kind = value.get("type")
    raw = value.get("value")
    if kind == "null" or raw is None:
        return None
    if kind == "integer":
        return int(raw)
    if kind == "float":
        return float(raw)
    if kind == "blob":
        return base64.b64decode(raw)
    return raw


def split_statements(sql_script: str) -> list[str]:
    """Split a SQL script into single statements (Hrana executes one per request)."""
    statements: list[str] = []
    buf: list[str] = []
    for line in sql_script.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buf.append(line)
        if ";" in line:
            text = "\n".join(buf)
            for part in text.split(";"):
                if part.strip():
                    statements.append(part.strip())
            buf = []
    if buf:
        text = "\n".join(buf).strip()
        if text:
            statements.append(text)
    return statements


class Database:
    """Unified synchronous interface over Turso HTTP or local libsql/SQLite."""

    def __init__(self, url: str | None = None, token: str | None = None):
        self.url = url if url is not None else __import__("os").environ.get("TURSO_DATABASE_URL", "")
        self.token = token if token is not None else __import__("os").environ.get("TURSO_AUTH_TOKEN", "")
        self.mode = (
            "turso"
            if self.url.startswith(("libsql://", "https://", "http://"))
            else "sqlite"
        )
        self._lock = threading.Lock()

        if self.mode == "turso":
            if not self.token:
                raise RuntimeError("TURSO_AUTH_TOKEN is required for a remote Turso database")
            self.base = (
                "https://" + self.url[len("libsql://"):]
                if self.url.startswith("libsql://")
                else self.url.rstrip("/")
            )
            from urllib.parse import urlparse
            self.host = urlparse(self.base).hostname or ""
            self._cached_ip: str | None = None
            try:
                # Warm DNS once; cached IP is used as a fallback if later lookups fail.
                infos = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
                if infos:
                    self._cached_ip = infos[0][4][0]
            except OSError:
                pass
        else:
            path = self.url[5:] if self.url.startswith("file:") else (self.url or "./data/hush.db")
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute("PRAGMA journal_mode = WAL")

    @property
    def backend_name(self) -> str:
        return "turso" if self.mode == "turso" else "sqlite"

    def _post_to_cached_ip(self, path: str, data: bytes) -> dict[str, Any]:
        """Bypass flaky local DNS while preserving TLS SNI and certificate validation."""
        class _SniHTTPSConnection(http.client.HTTPSConnection):
            def __init__(self, ip: str, sni_host: str, **kwargs):
                super().__init__(ip, **kwargs)
                self._sni_host = sni_host

            def connect(self):
                self.sock = socket.create_connection(
                    (self.host, self.port), self.timeout, self.source_address
                )
                self.sock = self._context.wrap_socket(self.sock, server_hostname=self._sni_host)

        conn = _SniHTTPSConnection(
            self._cached_ip,
            self.host,
            port=443,
            timeout=DEFAULT_TIMEOUT,
            context=ssl.create_default_context(),
        )
        try:
            conn.request(
                "POST",
                path,
                body=data,
                headers={
                    "Host": self.host,
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            if resp.status >= 400:
                raise RuntimeError(f"Turso HTTP {resp.status}: {raw[:500]}")
            return json.loads(raw)
        finally:
            conn.close()

    def _pipeline(self, statements: Sequence[tuple[str, Sequence[Any]]]) -> list[dict[str, Any]]:
        payload = {
            "requests": [
                {
                    "type": "execute",
                    "stmt": {
                        "sql": sql,
                        "args": [encode_value(p) for p in params],
                    },
                }
                for sql, params in statements
            ] + [{"type": "close"}]
        }
        req = urllib.request.Request(
            f"{self.base}/v2/pipeline",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        body = None
        last_error: Exception | None = None
        for attempt in range(6):
            try:
                with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                if self._cached_ip is None:
                    try:
                        infos = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
                        if infos:
                            self._cached_ip = infos[0][4][0]
                    except OSError:
                        pass
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(f"Turso HTTP {exc.code}: {detail}") from exc
            except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
                last_error = exc
                # If local DNS is flaky, retry against the last known-good IP with TLS SNI.
                if self._cached_ip and attempt >= 1:
                    try:
                        body = self._post_to_cached_ip("/v2/pipeline", json.dumps(payload).encode("utf-8"))
                        break
                    except Exception as ip_exc:
                        last_error = ip_exc
                if attempt < 5:
                    time.sleep(min(0.4 * (attempt + 1), 2.0))
        if body is None:
            raise RuntimeError(f"Turso connection failed after 6 attempts: {last_error}")

        results = body.get("results", [])
        for item in results:
            if item.get("type") == "error":
                raise RuntimeError(f"Turso SQL error: {item.get('error', {})}")
        return results

    def execute(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any]:
        return self.pipeline([(sql, params)])[0]

    def pipeline(self, statements: Sequence[tuple[str, Sequence[Any]]]) -> list[dict[str, Any]]:
        if not statements:
            return []
        if self.mode == "turso":
            with self._lock:
                raw = self._pipeline(statements)
            out = []
            for item in raw:
                if item.get("type") == "error":
                    raise RuntimeError(f"Turso SQL error: {item.get('error', {})}")
                response = item.get("response", {})
                if response.get("type") != "execute":
                    continue
                result = response.get("result", {})
                cols = [c["name"] for c in result.get("cols", [])]
                rows = [
                    {col: decode_value(cell) for col, cell in zip(cols, row)}
                    for row in result.get("rows", [])
                ]
                out.append(
                    {
                        "columns": cols,
                        "rows": rows,
                        "rows_read": result.get("rows_read", 0),
                        "rows_written": result.get(
                            "rows_written", result.get("affected_row_count", 0)
                        ),
                        "lastrowid": result.get("last_insert_rowid"),
                    }
                )
            return out

        with self._lock:
            out = []
            for sql, params in statements:
                cur = self._conn.execute(sql, tuple(params))
                cols = [d[0] for d in (cur.description or [])]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()] if cols else []
                out.append(
                    {
                        "columns": cols,
                        "rows": rows,
                        "rows_read": len(rows),
                        "rows_written": cur.rowcount if cur.rowcount > 0 else 0,
                        "lastrowid": cur.lastrowid,
                    }
                )
            return out

    def rows(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return self.execute(sql, params)["rows"]

    def one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        rows = self.rows(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        if self.mode == "sqlite":
            with self._lock:
                self._conn.close()

    def init_schema(self, schema_path: str | Path | None = None) -> None:
        if schema_path is None:
            schema_path = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
        statements = split_statements(Path(schema_path).read_text(encoding="utf-8"))
        # Execute sequentially so CREATE INDEX following CREATE TABLE is ordered.
        for stmt in statements:
            self.execute(stmt)


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
