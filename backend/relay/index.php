<?php
declare(strict_types=1);

require __DIR__ . '/src/Turso.php';
require __DIR__ . '/src/Identity.php';
require __DIR__ . '/src/Relay.php';

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');
header('X-Frame-Options: DENY');
header('Strict-Transport-Security: max-age=31536000; includeSubDomains');
header('Cache-Control: no-store');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Headers: Content-Type, X-Hush-Id, X-Hush-Ts, X-Hush-Nonce, X-Hush-Sig, X-Hush-Dh');
header('Access-Control-Allow-Methods: GET, POST, PATCH, DELETE, OPTIONS');

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if ($method === 'OPTIONS') {
    http_response_code(204);
    exit;
}

$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
$query = $_SERVER['QUERY_STRING'] ?? '';
$rawBody = file_get_contents('php://input') ?: '';

try {
    $db = new Hush\Turso();
    $relay = new Hush\Relay($db);
    [$status, $payload] = $relay->handle($method, $path, $query, $rawBody);
} catch (Throwable $e) {
    $status = 500;
    $payload = ['error' => 'internal_error'];
}
http_response_code($status);
echo json_encode($payload, JSON_UNESCAPED_SLASHES);
