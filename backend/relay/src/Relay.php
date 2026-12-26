<?php
declare(strict_types=1);

namespace Hush;

use RuntimeException;

/** Anonymous E2EE envelope relay. Only ciphertext is ever persisted. */
final class Relay
{
    private const MAX_CLOCK_SKEW = 300;
    private const MAX_BODY_BYTES = 65536;
    private const MAX_TTL = 86400;

    public function __construct(private Turso $db) {}

    private static function header(string $name): string
    {
        $normalized = strtoupper(str_replace('-', '_', $name));
        if (isset($_SERVER['HTTP_' . $normalized])) return (string)$_SERVER['HTTP_' . $normalized];
        if (function_exists('getallheaders')) {
            foreach (getallheaders() as $k => $v) {
                if (strcasecmp($k, $name) === 0) return (string)$v;
            }
        }
        return '';
    }

    /** @return array{0: ?string, 1: ?array{0: int, 1: array}} */
    private function authenticate(string $method, string $fullPath, string $body): array
    {
        $pk = self::header('X-Hush-Id');
        $ts = self::header('X-Hush-Ts');
        $nonce = self::header('X-Hush-Nonce');
        $sig = self::header('X-Hush-Sig');
        $dh = self::header('X-Hush-Dh');

        if ($pk === '' || $ts === '' || $nonce === '' || $sig === '') {
            return [null, [401, ['error' => 'identity_required']]];
        }
        if (!ctype_digit($ts) || abs(time() - (int)$ts) > self::MAX_CLOCK_SKEW) {
            return [null, [401, ['error' => 'stale_request']]];
        }
        $pkBytes = Identity::b64uDecode($pk);
        if ($pkBytes === null || strlen($pkBytes) !== 32) {
            return [null, [401, ['error' => 'invalid_identity']]];
        }
        if (strlen($nonce) < 8 || strlen($nonce) > 64) {
            return [null, [401, ['error' => 'invalid_nonce']]];
        }
        if ($dh !== '') {
            $dhBytes = Identity::b64uDecode($dh);
            if ($dhBytes === null || strlen($dhBytes) !== 32) {
                return [null, [401, ['error' => 'invalid_dh_key']]];
            }
        }
        if (strlen($body) > self::MAX_BODY_BYTES) {
            return [null, [413, ['error' => 'body_too_large']]];
        }
        if (!Identity::verify($pk, $sig, $ts, $nonce, $method, $fullPath, $body)) {
            return [null, [401, ['error' => 'invalid_signature']]];
        }

        $now = time();
        $bucket = substr(hash('sha256', 'hush-write:' . $pk . ':' . intdiv($now, 3600)), 0, 24);
        $window = (int)(getenv('HUSH_WINDOW_SECONDS') ?: 60);
        $limit = (int)(getenv('HUSH_MAX_WRITES_PER_WINDOW') ?: 60);
        $windowStart = $now - $window;

        $res = $this->db->pipeline([
            ['INSERT OR IGNORE INTO nonces (pk, nonce, ts) VALUES (?, ?, ?)', [$pk, $nonce, (int)$ts]],
            [
                'INSERT INTO rate_limits (bucket, window_start, count) VALUES (?, ?, 1) '
                . 'ON CONFLICT(bucket) DO UPDATE SET '
                . 'count = CASE WHEN rate_limits.window_start < ? THEN 1 ELSE rate_limits.count + 1 END, '
                . 'window_start = CASE WHEN rate_limits.window_start < ? THEN ? ELSE rate_limits.window_start END',
                [$bucket, $now, $windowStart, $windowStart, $now],
            ],
            ['SELECT count FROM rate_limits WHERE bucket = ?', [$bucket]],
            [
                'INSERT INTO identities (pk, dh_pk, first_seen, last_seen) VALUES (?, ?, ?, ?) '
                . 'ON CONFLICT(pk) DO UPDATE SET '
                . 'dh_pk = CASE WHEN excluded.dh_pk != \'\' THEN excluded.dh_pk ELSE identities.dh_pk END, '
                . 'last_seen = excluded.last_seen',
                [$pk, $dh, $now, $now],
            ],
        ]);
        if (($res[0]['rows_written'] ?? 0) === 0) {
            return [null, [401, ['error' => 'replayed_nonce']]];
        }
        if (($res[2]['rows'][0]['count'] ?? 0) > $limit) {
            return [null, [429, ['error' => 'rate_limited']]];
        }
        return [$pk, null];
    }

    /** @return array{0: int, 1: array} */
    public function handle(string $method, string $path, string $query, string $rawBody): array
    {
        try {
            if ($method === 'GET' && $path === '/health') {
                return [200, [
                    'status' => 'ok',
                    'service' => 'hush-relay',
                    'database' => $this->db->mode(),
                    'anonymous' => true,
                    'e2ee' => true,
                ]];
            }

            parse_str($query, $params);
            $fullPath = $path . ($query !== '' ? '?' . $query : '');
            [$pk, $err] = $this->authenticate($method, $fullPath, $rawBody);
            if ($err !== null) return $err;

            if ($path === '/v1/relay' && $method === 'POST') {
                $data = json_decode($rawBody, true);
                if (!is_array($data)) return [400, ['error' => 'invalid_json']];
                $recipient = (string)($data['recipient'] ?? '');
                $room = (string)($data['room'] ?? 'whispers');
                $ciphertext = (string)($data['ciphertext'] ?? '');
                $nonceB64 = (string)($data['nonce'] ?? '');
                $ttl = (int)($data['ttl_seconds'] ?? 86400);
                if ($ttl < 1 || $ttl > self::MAX_TTL) return [400, ['error' => 'invalid_ttl']];
                if ($recipient !== '*') {
                    $rBytes = Identity::b64uDecode($recipient);
                    if ($rBytes === null || strlen($rBytes) !== 32) {
                        return [400, ['error' => 'invalid_recipient']];
                    }
                    if (!$this->db->one('SELECT pk FROM identities WHERE pk = ?', [$recipient])) {
                        return [404, ['error' => 'recipient_unknown']];
                    }
                }
                if (!preg_match('/^[a-z0-9-]{1,40}$/', $room)) return [400, ['error' => 'invalid_room']];
                $cipherBytes = base64_decode($ciphertext, true);
                if ($cipherBytes === false || strlen($cipherBytes) < 16 || strlen($cipherBytes) > 16384) {
                    return [400, ['error' => 'invalid_ciphertext']];
                }
                $gcmNonce = base64_decode($nonceB64, true);
                if ($gcmNonce === false || strlen($gcmNonce) !== 12) {
                    return [400, ['error' => 'invalid_nonce']];
                }
                $now = time();
                $id = Identity::b64uEncode(random_bytes(12));
                $expires = $now + $ttl;
                $this->db->execute(
                    'INSERT INTO relay_messages (id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, expires_at, created_at) '
                    . 'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                    [$id, $pk, $recipient, $room, $ciphertext, $nonceB64, $expires, $now]
                );
                return [201, ['id' => $id, 'expires_at' => $expires]];
            }

            if ($path === '/v1/relay' && $method === 'GET') {
                $now = time();
                if (isset($params['room'])) {
                    $room = (string)$params['room'];
                    $since = (int)($params['since'] ?? 0);
                    $rows = $this->db->rows(
                        'SELECT id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, created_at, expires_at '
                        . 'FROM relay_messages WHERE recipient_pk = \'*\' AND room_slug = ? AND consumed = 0 '
                        . 'AND expires_at > ? AND created_at > ? ORDER BY created_at ASC LIMIT 50',
                        [$room, $now, $since]
                    );
                } else {
                    $rows = $this->db->rows(
                        'SELECT id, sender_pk, recipient_pk, room_slug, ciphertext, nonce_b64, created_at, expires_at '
                        . 'FROM relay_messages WHERE recipient_pk = ? AND consumed = 0 AND expires_at > ? '
                        . 'ORDER BY created_at ASC LIMIT 50',
                        [$pk, $now]
                    );
                    if ($rows) {
                        $ids = array_map(static fn($r) => $r['id'], $rows);
                        $placeholders = implode(',', array_fill(0, count($ids), '?'));
                        $this->db->execute(
                            'UPDATE relay_messages SET consumed = 1 WHERE id IN (' . $placeholders . ') AND recipient_pk = ?',
                            array_merge($ids, [$pk])
                        );
                    }
                }
                return [200, ['messages' => $rows]];
            }

            if ($method === 'DELETE' && preg_match('#^/v1/relay/([A-Za-z0-9_-]{10,40})$#', $path, $m)) {
                $res = $this->db->execute(
                    'UPDATE relay_messages SET consumed = 1, ciphertext = \'\' WHERE id = ? AND sender_pk = ?',
                    [$m[1], $pk]
                );
                if (($res['rows_written'] ?? 0) === 0) return [404, ['error' => 'message_not_found']];
                return [200, ['deleted' => true]];
            }

            return [404, ['error' => 'not_found']];
        } catch (RuntimeException $exc) {
            return [503, ['error' => 'backend_unavailable', 'detail' => substr($exc->getMessage(), 0, 200)]];
        }
    }
}
