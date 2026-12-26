# Deployment

Hush runs as stateless functions/web services backed by a single managed **Turso** (libsql) database.

## Vercel (active production deployment)

The live deployment is **https://hush-rho-eight.vercel.app** — a single Django WSGI Vercel Function
serving both `/v1/*` API endpoints and `/v1/relay` E2EE envelope endpoints. Vercel has no PHP
runtime, so the relay on Vercel uses the protocol-identical Python handler
(`backend/api/core/relay_views.py`); the canonical PHP implementation remains in `backend/relay`
for Docker / VPS / Render deployments and shares the same Turso schema and signature protocol.

Deploy from `backend/api`:

```bash
cd backend/api
vercel deploy --prod --yes --name hush \
  --env TURSO_DATABASE_URL=libsql://... \
  --env TURSO_AUTH_TOKEN=... \
  --env DJANGO_SECRET_KEY=... \
  --env DJANGO_ALLOWED_HOSTS=.vercel.app \
  --env DJANGO_DEBUG=false \
  --env HUSH_RELAY_URL=https://hush-rho-eight.vercel.app
```

`endpoints.json` at the repository root publishes the current public URLs; installed apps
discover changes automatically.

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
