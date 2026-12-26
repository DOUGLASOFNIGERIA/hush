"""Idempotent Render deployment for Hush.

Reads credentials from the gitignored .env at the repository root and creates or
updates the Django API and PHP relay web services on Render.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.render.com/v1"


def load_env() -> dict[str, str]:
    out = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def call(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ['RENDER_API_KEY']}",
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Render {method} {path} -> {exc.code}: {exc.read().decode()[:600]}")


def main():
    env = load_env()
    existing = call("GET", "/services?limit=100")
    owner_id = os.environ.get("RENDER_OWNER_ID") or (
        existing[0]["service"]["ownerId"] if existing else None
    )
    if not owner_id:
        raise RuntimeError("Set RENDER_OWNER_ID to your Render workspace owner ID")
    print(f"ownerId={owner_id}")

    services = {
        "hush-api": {
            "dockerfilePath": "./deploy/Dockerfile.api",
            "healthCheckPath": "/health",
            "envVars": {
                "PORT": "8000",
                "DJANGO_DEBUG": "false",
                "DJANGO_SECRET_KEY": env["DJANGO_SECRET_KEY"],
                "DJANGO_ALLOWED_HOSTS": env.get("DJANGO_ALLOWED_HOSTS", ".onrender.com"),
                "TURSO_DATABASE_URL": env["TURSO_DATABASE_URL"],
                "TURSO_AUTH_TOKEN": env["TURSO_AUTH_TOKEN"],
                "HUSH_RELAY_URL": env.get("HUSH_RELAY_URL", "https://hush-relay.onrender.com"),
                "HUSH_INTERNAL_SECRET": env.get("HUSH_INTERNAL_SECRET", ""),
            },
        },
        "hush-relay": {
            "dockerfilePath": "./deploy/Dockerfile.relay",
            "healthCheckPath": "/health",
            "envVars": {
                "PORT": "8080",
                "TURSO_DATABASE_URL": env["TURSO_DATABASE_URL"],
                "TURSO_AUTH_TOKEN": env["TURSO_AUTH_TOKEN"],
            },
        },
    }

    current = {item["service"]["name"]: item["service"] for item in existing}
    for name, spec in services.items():
        env_vars = [{"key": k, "value": v} for k, v in spec["envVars"].items()]
        if name in current:
            svc = current[name]
            sid = svc["id"]
            print(f"updating {name} ({sid})")
            call("PUT", f"/services/{sid}/env-vars", env_vars)
            print(f"  url: {svc.get('serviceDetails', {}).get('url', '')}")
        else:
            payload = {
                "type": "web_service",
                "name": name,
                "ownerId": owner_id,
                "repo": "https://github.com/DOUGLASOFNIGERIA/hush",
                "branch": "main",
                "runtime": "docker",
                "plan": "free",
                "region": "oregon",
                "serviceDetails": {
                    "env": "docker",
                    "docker": {
                        "dockerfilePath": spec["dockerfilePath"],
                        "dockerContext": ".",
                        "dockerCommand": "",
                    },
                },
                "healthCheckPath": spec["healthCheckPath"],
                "envVars": env_vars,
            }
            created = call("POST", "/services", payload)
            svc = created.get("service", created)
            print(f"created {name} ({svc.get('id')}) -> {svc.get('serviceDetails', {}).get('url', '')}")


if __name__ == "__main__":
    main()
