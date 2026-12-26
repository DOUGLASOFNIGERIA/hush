# Deployment

Hush runs as two stateless web services backed by a single managed **Turso** (libsql) database.

## Turso database

```bash
turso db create hush-prod --location aws-us-east-1
turso db show hush-prod --url
turso db tokens create hush-prod
turso db shell hush-prod < db/schema.sql
```

Store the returned URL (`libsql://...turso.io`) in `TURSO_DATABASE_URL` and the token in
`TURSO_AUTH_TOKEN` for **both** services. The schema is idempotent and is also applied on
API startup by `deploy/init_schema.py`.

## Render

Apply `render.yaml` as a Blueprint, or create two Docker web services from this repo:

| Service | Dockerfile | Port | Health check |
| --- | --- | --- | --- |
| `hush-api` (Django) | `deploy/Dockerfile.api` | `$PORT` (8000) | `/health` |
| `hush-relay` (PHP) | `deploy/Dockerfile.relay` | `$PORT` (8080) | `/health` |

Required environment variables on both services: `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`.
Django additionally needs `DJANGO_SECRET_KEY` (random), `DJANGO_ALLOWED_HOSTS=.onrender.com`,
`DJANGO_DEBUG=false`, and `HUSH_RELAY_URL` (public URL of the PHP relay).

## Mobile app

The React Native app reads `EXPO_PUBLIC_API_URL` and `EXPO_PUBLIC_RELAY_URL` at build time,
falling back to `app.json` `extra.apiUrl` / `extra.relayUrl`.

```bash
cd mobile
EXPO_PUBLIC_API_URL=https://hush-api.onrender.com \
EXPO_PUBLIC_RELAY_URL=https://hush-relay.onrender.com \
npm install
npm run typecheck
```

Production builds: `npx expo run:android --variant release` (bare/prebuild) or `eas build --platform android` (Expo EAS).

## Anonymity operations checklist

- Gunicorn `--access-logfile /dev/null`; Apache has no `CustomLog`.
- No `django.contrib.sessions`, `django.contrib.auth`, or cookies anywhere.
- `NoIpMiddleware` strips `REMOTE_ADDR` and forwarded-for headers before views run.
- No analytics, crash reporters, or third-party SDKs in the mobile app.
- Android `allowBackup="false"`; identity keys stored with `WHEN_UNLOCKED_THIS_DEVICE_ONLY`.
- Both backends enforce Ed25519 request signatures, timestamp skew (5 min), nonce replay protection, and shared rate limits.
