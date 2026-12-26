# Hush

**Anonymous speech, by design.** No accounts, no emails, no phone numbers, no usernames, no tracking, no analytics. Open the app and speak.

Hush is a production-oriented, mobile-first anonymous publishing platform built with:

| Layer | Technology |
| --- | --- |
| Mobile app | React Native (Expo, TypeScript) |
| Primary API | Django 6 (Python) |
| Encrypted relay | PHP 8.4 (ext-sodium) |
| Database | Turso (libsql / SQLite over Hrana HTTP API) |
| Hosting | Render (Django + PHP web services) |

## Anonymity model

1. **Zero registration.** On first launch the app generates a random Ed25519 identity keypair and an X25519 key-exchange keypair in the device's OS secure keystore (Keychain / Android Keystore). Nothing identifying is ever requested.
2. **Proof-of-possession, not accounts.** Each request carries the Ed25519 public key and a signature over `timestamp.nonce.method.path.bodyHash`. Both backends verify the signature and reject replays (5-minute window + nonce table). The server never sees the private key.
3. **No IP retention.** The application never writes client IP addresses, user agents, or cookies to the database. Gunicorn access logging is disabled and `X-Forwarded-For` is ignored by application code.
4. **Burnable identity.** Rotating your identity in Settings discards the local keypair. The old public key becomes a stranger — no link to the new one.
5. **Private envelopes are end-to-end encrypted.** The PHP relay stores only ciphertext encrypted on-device with X25519 + HKDF-SHA256 + AES-256-GCM. The relay cannot read message bodies.
6. **Legal-baseline content controls.** Free speech is the default; the platform includes per-post reporting and a moderation queue for illegal content (e.g. CSAM, credible threats, doxxing) as required by law and app stores. There is no algorithmic censorship, no political moderation, and no identity de-anonymization capability.

## Repository layout

```
mobile/          React Native (Expo) application
backend/api/     Django REST API (feed, posts, votes, reports, identities)
backend/relay/   PHP encrypted envelope relay service
db/schema.sql    Turso/libsql schema shared by both backends
deploy/          Dockerfiles and Render deployment manifests
docs/            Architecture, privacy, and operations documentation
scripts/         Dev/test helpers
```

## Quick start

```bash
# 1. Database (Turso cloud or local libsql/SQLite)
cp .env.example .env
# Set TURSO_DATABASE_URL=libsql://<db>-<org>.turso.io and TURSO_AUTH_TOKEN=<token>
# For local development, leave TURSO_DATABASE_URL=file:./data/hush.db

# 2. Apply schema (works with tursodb.exe, sqlite3, or the Turso CLI)
turso db shell <db-name> < db/schema.sql

# 3. Django API
cd backend/api && pip install -r requirements.txt && python manage.py runserver 8000

# 4. PHP relay
cd backend/relay && php -S 0.0.0.0:8001 router.php

# 5. Mobile app
cd mobile && npm install && npx expo start
```

## Deployment

**Live production (Vercel):** https://hush-rho-eight.vercel.app — Django API + E2EE relay backed by
the provisioned Turso database `hush-prod`. Current URLs are published in `endpoints.json` and
discovered automatically by the mobile app.

`render.yaml` + Dockerfiles are also included if you prefer Render (requires a payment method on
the Render workspace); run `python scripts/deploy_render.py` after adding billing.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Render deployment, environment variables, and Turso provisioning.

### Verification

```bash
API_URL=https://<api-host> RELAY_URL=https://<relay-host> python scripts/e2e_check.py
```

Runs the complete mobile protocol end-to-end: Ed25519 signed posts, votes, comments,
edits/deletes, and X25519 + AES-256-GCM private whispers through the PHP relay.

## License

MIT — see [LICENSE](LICENSE).
