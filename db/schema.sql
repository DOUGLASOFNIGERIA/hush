-- Hush — Turso / libsql schema (SQLite dialect)
-- Shared by the Django API and the PHP encrypted relay.
-- No IP addresses, user agents, cookies, emails, or phone numbers are stored.

CREATE TABLE IF NOT EXISTS identities (
  pk TEXT PRIMARY KEY,               -- base64url Ed25519 public key (32 bytes)
  dh_pk TEXT NOT NULL DEFAULT '',    -- base64url X25519 public key for E2EE
  first_seen INTEGER NOT NULL,
  last_seen INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS nonces (
  pk TEXT NOT NULL,
  nonce TEXT NOT NULL,
  ts INTEGER NOT NULL,
  PRIMARY KEY (pk, nonce)
);
CREATE INDEX IF NOT EXISTS idx_nonces_ts ON nonces(ts);

CREATE TABLE IF NOT EXISTS rooms (
  slug TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS posts (
  id TEXT PRIMARY KEY,
  room_slug TEXT NOT NULL REFERENCES rooms(slug),
  parent_id TEXT REFERENCES posts(id) ON DELETE CASCADE,
  author_pk TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  edited_at INTEGER,
  deleted INTEGER NOT NULL DEFAULT 0,
  score INTEGER NOT NULL DEFAULT 0,
  reports INTEGER NOT NULL DEFAULT 0,
  hidden INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_posts_room_created ON posts(room_slug, deleted, hidden, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_parent ON posts(parent_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_pk, created_at DESC);

CREATE TABLE IF NOT EXISTS votes (
  post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  voter_pk TEXT NOT NULL,
  value INTEGER NOT NULL CHECK(value IN (-1, 1)),
  created_at INTEGER NOT NULL,
  PRIMARY KEY (post_id, voter_pk)
);

CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  reporter_pk TEXT NOT NULL,
  reason TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(post_id, reporter_pk)
);

CREATE TABLE IF NOT EXISTS rate_limits (
  bucket TEXT PRIMARY KEY,
  window_start INTEGER NOT NULL,
  count INTEGER NOT NULL
);

-- E2EE envelopes. Only ciphertext is stored; the relay has no decryption keys.
CREATE TABLE IF NOT EXISTS relay_messages (
  id TEXT PRIMARY KEY,
  sender_pk TEXT NOT NULL,
  recipient_pk TEXT NOT NULL,        -- '*' means broadcast to a room
  room_slug TEXT NOT NULL DEFAULT 'whispers',
  ciphertext TEXT NOT NULL,          -- base64 AES-256-GCM ciphertext + tag
  nonce_b64 TEXT NOT NULL,           -- base64 12-byte GCM nonce
  expires_at INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  consumed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_relay_recipient ON relay_messages(recipient_pk, consumed, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_relay_room ON relay_messages(room_slug, consumed, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_relay_expires ON relay_messages(expires_at);

CREATE TABLE IF NOT EXISTS moderation_events (
  id TEXT PRIMARY KEY,
  post_id TEXT NOT NULL,
  action TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);

INSERT OR IGNORE INTO rooms (slug, title, description, created_at) VALUES
  ('free-speech', 'Free Speech', 'Unmoderated open discussion. Speak your mind.', 1700000000),
  ('whispers', 'Whispers', 'Anonymous confessions and quiet thoughts.', 1700000000),
  ('questions', 'Ask Anything', 'No question is too strange.', 1700000000),
  ('tech', 'Tech & Code', 'Builds, bugs, and bold opinions.', 1700000000),
  ('art', 'Art & Ideas', 'Creative work, writing, and inspiration.', 1700000000),
  ('support', 'Support', 'For when you need someone to listen.', 1700000000);
