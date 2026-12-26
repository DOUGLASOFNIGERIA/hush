<?php
declare(strict_types=1);

namespace Hush;

use PDO;
use RuntimeException;

/** Turso (libsql) Hrana v2 HTTP pipeline client with local SQLite fallback. */
final class Turso
{
    private bool $remote;
    private string $baseUrl;
    private string $token;
    private ?PDO $pdo = null;

    public function __construct(?string $url = null, ?string $token = null)
    {
        $this->url = $url ?? (getenv('TURSO_DATABASE_URL') ?: '');
        $this->token = $token ?? (getenv('TURSO_AUTH_TOKEN') ?: '');
        $this->remote = str_starts_with($this->url, 'libsql://')
            || str_starts_with($this->url, 'https://')
            || str_starts_with($this->url, 'http://');

        if ($this->remote) {
            if ($this->token === '') {
                throw new RuntimeException('TURSO_AUTH_TOKEN is required for remote Turso');
            }
            $this->baseUrl = str_starts_with($this->url, 'libsql://')
                ? 'https://' . substr($this->url, strlen('libsql://'))
                : rtrim($this->url, '/');
        } else {
            $path = str_starts_with($this->url, 'file:') ? substr($this->url, 5) : ($this->url ?: __DIR__ . '/../../data/hush.db');
            $dir = dirname($path);
            if (!is_dir($dir)) {
                mkdir($dir, 0775, true);
            }
            $this->pdo = new PDO('sqlite:' . $path, null, null, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            ]);
            $this->pdo->exec('PRAGMA foreign_keys = ON');
            $this->pdo->exec('PRAGMA journal_mode = WAL');
        }
    }

    private string $url;

    private static function encodeValue(mixed $v): array
    {
        if ($v === null) return ['type' => 'null'];
        if (is_int($v)) return ['type' => 'integer', 'value' => (string)$v];
        if (is_float($v)) return ['type' => 'float', 'value' => (string)$v];
        if (is_bool($v)) return ['type' => 'integer', 'value' => $v ? '1' : '0'];
        return ['type' => 'text', 'value' => (string)$v];
    }

    private static function decodeValue(array $v): mixed
    {
        $type = $v['type'] ?? 'null';
        $raw = $v['value'] ?? null;
        return match ($type) {
            'null' => null,
            'integer' => $raw === null ? null : (int)$raw,
            'float' => $raw === null ? null : (float)$raw,
            default => $raw,
        };
    }

    /** @param array<int, array{0: string, 1: array}> $statements */
    public function pipeline(array $statements): array
    {
        if (!$statements) return [];
        if (!$this->remote) {
            $out = [];
            foreach ($statements as [$sql, $params]) {
                $stmt = $this->pdo->prepare($sql);
                $stmt->execute(array_values($params));
                $cols = [];
                $rows = [];
                for ($i = 0; $i < $stmt->columnCount(); $i++) {
                    $meta = $stmt->getColumnMeta($i);
                    if ($meta) $cols[] = $meta['name'];
                }
                if ($cols) {
                    foreach ($stmt->fetchAll(PDO::FETCH_NUM) as $r) {
                        $rows[] = array_combine($cols, $r);
                    }
                }
                $out[] = ['rows' => $rows, 'rows_written' => $stmt->rowCount()];
            }
            return $out;
        }

        $requests = [];
        foreach ($statements as [$sql, $params]) {
            $requests[] = [
                'type' => 'execute',
                'stmt' => [
                    'sql' => $sql,
                    'args' => array_map([self::class, 'encodeValue'], array_values($params)),
                ],
            ];
        }
        $requests[] = ['type' => 'close'];
        $ch = curl_init($this->baseUrl . '/v2/pipeline');
        curl_setopt_array($ch, [
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => json_encode(['requests' => $requests], JSON_UNESCAPED_SLASHES),
            CURLOPT_HTTPHEADER => [
                'Authorization: Bearer ' . $this->token,
                'Content-Type: application/json',
                'Accept: application/json',
            ],
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 15,
        ]);
        $raw = curl_exec($ch);
        $status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $err = curl_error($ch);
        curl_close($ch);
        if ($raw === false) {
            throw new RuntimeException('Turso request failed: ' . $err);
        }
        $body = json_decode($raw, true);
        if ($status >= 400) {
            throw new RuntimeException('Turso HTTP ' . $status . ': ' . substr($raw, 0, 300));
        }
        $out = [];
        foreach ($body['results'] ?? [] as $item) {
            if (($item['type'] ?? '') === 'error') {
                throw new RuntimeException('Turso SQL error: ' . json_encode($item['error'] ?? []));
            }
            $res = $item['response'] ?? [];
            if (($res['type'] ?? '') !== 'execute') continue;
            $res = $res['result'] ?? [];
            $cols = array_map(static fn($c) => $c['name'], $res['cols'] ?? []);
            $rows = [];
            foreach ($res['rows'] ?? [] as $row) {
                $decoded = [];
                foreach ($cols as $i => $col) {
                    $decoded[$col] = self::decodeValue($row[$i] ?? ['type' => 'null']);
                }
                $rows[] = $decoded;
            }
            $out[] = ['rows' => $rows, 'rows_written' => $res['rows_written'] ?? ($res['affected_row_count'] ?? 0)];
        }
        return $out;
    }

    public function execute(string $sql, array $params = []): array
    {
        return $this->pipeline([[$sql, $params]])[0];
    }

    public function rows(string $sql, array $params = []): array
    {
        return $this->execute($sql, $params)['rows'];
    }

    public function one(string $sql, array $params = []): ?array
    {
        $rows = $this->rows($sql, $params);
        return $rows[0] ?? null;
    }

    public function mode(): string
    {
        return $this->remote ? 'turso' : 'sqlite';
    }

    public function close(): void
    {
        $this->pdo = null;
    }

    public function initSchema(string $path): void
    {
        $script = file_get_contents($path);
        if ($script === false) throw new RuntimeException('Cannot read schema: ' . $path);
        foreach (preg_split('/;\s*(?:\r?\n|$)/', $script) ?: [] as $raw) {
            $sql = trim(preg_replace('/^\s*--.*$/m', '', $raw) ?? '');
            if ($sql !== '') $this->execute($sql);
        }
    }
}
