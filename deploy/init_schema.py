"""Idempotent schema bootstrap for production deployments."""
import sys

sys.path.insert(0, "/app/api")
from turso_client import Database

db = Database()
db.init_schema("/app/db/schema.sql")
print(f"schema ready ({db.backend_name})", flush=True)
