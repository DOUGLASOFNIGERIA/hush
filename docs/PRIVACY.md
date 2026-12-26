# Privacy & Threat Model

Hush is designed so that the operator **cannot** de-anonymize a speaker from application data.

## What Hush does not collect

- No accounts, emails, phone numbers, usernames, or passwords.
- No IP addresses: `NoIpMiddleware` strips `REMOTE_ADDR`, `X-Forwarded-For`, `X-Real-IP`, and
  `User-Agent` before views run; Gunicorn runs with `--access-logfile /dev/null`; Apache has no
  `CustomLog`; Django has no `django.contrib.sessions` or `django.contrib.auth`, so no cookies are issued.
- No analytics, telemetry, ad SDKs, crash reporters, or third-party trackers in the mobile app.
- No device permissions: Android manifest declares zero runtime permissions.
- No cloud-key backups: identity keys are stored with `WHEN_UNLOCKED_THIS_DEVICE_ONLY` and
  `expo-secure-store`'s `allowBackup: false` plugin.

## What Hush does store

| Table | Contents |
| --- | --- |
| `identities` | Ed25519 public key + optional X25519 public key + timestamps |
| `posts` | Public key author tag, body, room, timestamps, score, report count |
| `votes`, `reports`, `nonces`, `rate_limits` | Public-key-derived pseudonyms and counters |
| `relay_messages` | **Ciphertext only** for private whispers, plus sender/recipient public keys and TTL |

## Cryptographic protocol

1. Device generates an Ed25519 signing keypair and an X25519 key-exchange keypair using OS RNG.
   Only the public keys ever leave the device (`X-Hush-Id` and `X-Hush-Dh`).
2. Every signed request carries `X-Hush-Sig = Ed25519_sign(ts.nonce.METHOD.full_path.sha256(body))`.
   Both the Django API and the PHP relay verify this signature with `cryptography` / `ext-sodium`,
   reject timestamps outside ±5 minutes, and consume the nonce once.
3. Private whispers derive a pairwise AES-256-GCM key with X25519 + HKDF-SHA256 using
   `salt="hush-e2ee-v1"` and `info=sorted(sender_pk, recipient_pk)`. The relay never sees plaintext
   or decryption keys.

## Honest limitations

- **Hosting-layer metadata:** the reverse proxy / hosting provider (Render, Cloudflare) may retain
  its own edge request logs outside the application's control. Use a privacy-respecting host or Tor
  if network-level anonymity against the host is required.
- **Traffic correlation:** an adversary with access to both the network and the database could
  correlate request timing with newly published posts. Hush does not attempt to hide timing.
- **Device compromise:** anyone with root/physical access to an unlocked device can read its keystore.
- **Free speech boundaries:** content that is illegal under applicable law (CSAM, credible threats,
  doxxing) can be reported anonymously and is auto-hidden on threshold. Hush has no political or
  viewpoint-based moderation, no algorithmic ranking, and no identity de-anonymization capability.
