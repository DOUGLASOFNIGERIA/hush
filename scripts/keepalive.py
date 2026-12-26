"""Self-healing local deployment watchdog for Hush.

Keeps the Django API and PHP relay running, maintains Cloudflare quick tunnels,
and publishes the current public HTTPS URLs to endpoints.json on GitHub whenever
a tunnel rotates. Installed mobile apps discover the new URLs automatically via
mobile/src/lib/config.ts (no reinstall needed).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(os.environ.get("HUSH_TMP", r"C:\Users\hp\AppData\Local\Temp\opencode"))
GH = str(os.environ.get("GH_BIN", TMP / "ghcli" / "bin" / "gh.exe"))
CF = str(os.environ.get("CLOUDFLARED_BIN", TMP / "cloudflared.exe"))
LOG_DIR = TMP / "hush-keepalive"
LOG_DIR.mkdir(parents=True, exist_ok=True)

SERVICES = {
    "api": {
        "port": 18000,
        "launcher": TMP / "start_hush_api.ps1",
    },
    "relay": {
        "port": 18081,
        "launcher": TMP / "start_hush_relay.ps1",
    },
}

URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
CHECK_INTERVAL = 30


def log(msg: str):
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def local_healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_local(name: str, spec: dict):
    if local_healthy(spec["port"]):
        return
    log(f"{name}: local service down, restarting")
    launcher = spec["launcher"]
    if launcher.exists():
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(launcher)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )


def public_healthy(url: str) -> bool:
    if not url:
        return False
    try:
        with urllib.request.urlopen(url + "/health", timeout=8) as r:
            if r.status != 200:
                return False
            data = json.loads(r.read().decode())
            return data.get("status") == "ok"
    except Exception:
        return False


def start_tunnel(name: str, port: int):
    log_file = LOG_DIR / f"{name}.log"
    fh = log_file.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [CF, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
        stdout=fh,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    deadline = time.time() + 60
    url = None
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        text = log_file.read_text(encoding="utf-8", errors="replace")
        match = URL_RE.search(text)
        if match:
            url = match.group(0)
            break
        time.sleep(1)
    if url is None:
        log(f"{name}: failed to obtain tunnel URL")
        try:
            proc.kill()
        except Exception:
            pass
        return None, None
    log(f"{name}: tunnel ready {url}")
    return proc, url


def publish(urls: dict[str, str]):
    path = ROOT / "endpoints.json"
    current = {}
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            current = {}
    if current.get("api") == urls.get("api") and current.get("relay") == urls.get("relay"):
        return
    payload = {
        "api": urls["api"],
        "relay": urls["relay"],
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    subprocess.run(["git", "add", "endpoints.json"], cwd=ROOT, check=True)
    res = subprocess.run(
        ["git", "diff", "--cached", "--quiet"], cwd=ROOT
    )
    if res.returncode == 0:
        return
    subprocess.run(
        ["git", "commit", "-m", "chore(endpoints): refresh live server URLs"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "-c", f"credential.helper=!{GH} auth git-credential", "push", "origin", "main"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log("published endpoints.json to GitHub")


def main():
    procs: dict[str, subprocess.Popen | None] = {k: None for k in SERVICES}
    urls: dict[str, str | None] = {k: None for k in SERVICES}

    while True:
        try:
            for name, spec in SERVICES.items():
                ensure_local(name, spec)
                if procs[name] is not None and procs[name].poll() is not None:
                    log(f"{name}: tunnel process exited")
                    procs[name] = None
                    urls[name] = None
                if urls[name] is None or not public_healthy(urls[name]):
                    log(f"{name}: refreshing tunnel (previous={urls[name]})")
                    if procs[name] is not None:
                        try:
                            procs[name].kill()
                        except Exception:
                            pass
                    procs[name], urls[name] = start_tunnel(name, spec["port"])
            if all(urls.values()):
                publish({"api": urls["api"], "relay": urls["relay"]})
        except Exception as exc:
            log(f"watchdog error: {exc}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
