<?php
declare(strict_types=1);

require __DIR__ . '/../src/Turso.php';
require __DIR__ . '/../src/Identity.php';
require __DIR__ . '/../src/Relay.php';

use Hush\Identity;
use Hush\Relay;
use Hush\Turso;

$remote = (getenv('HUSH_TEST_REMOTE') ?: '') === '1';
$tmp = sys_get_temp_dir() . '/hush-relay-test-' . bin2hex(random_bytes(6)) . '.db';
if (!$remote) {
    putenv('TURSO_DATABASE_URL=file:' . $tmp);
    putenv('TURSO_AUTH_TOKEN=');
}
putenv('HUSH_MIN_POST_INTERVAL_S=0');

$db = new Turso();
if (!$remote) {
    $db->initSchema(dirname(__DIR__, 3) . '/db/schema.sql');
}

function assertEq(mixed $expected, mixed $actual, string $label): void
{
    if ($expected !== $actual) {
        fwrite(STDERR, "FAIL $label: expected " . var_export($expected, true) . ' got ' . var_export($actual, true) . "\n");
        exit(1);
    }
    echo "PASS $label\n";
}

/** @return array{0: int, 1: array} */
function call(Relay $relay, string $method, string $path, string $query, ?array $body, string $pk, string $sk, ?string $nonce = null, ?string $ts = null): array
{
    $raw = $body === null ? '' : json_encode($body, JSON_UNESCAPED_SLASHES);
    $ts = (string)($ts ?? time());
    $nonce = $nonce ?? Identity::b64uEncode(random_bytes(12));
    $fullPath = $path . ($query !== '' ? '?' . $query : '');
    $msg = Identity::canonicalMessage($ts, $nonce, $method, $fullPath, $raw);
    $sig = Identity::b64uEncode(sodium_crypto_sign_detached($msg, $sk));
    $_SERVER['HTTP_X_HUSH_ID'] = $pk;
    $_SERVER['HTTP_X_HUSH_TS'] = $ts;
    $_SERVER['HTTP_X_HUSH_NONCE'] = $nonce;
    $_SERVER['HTTP_X_HUSH_SIG'] = $sig;
    $_SERVER['HTTP_X_HUSH_DH'] = Identity::b64uEncode(random_bytes(32));
    return $relay->handle($method, $path, $query, $raw);
}

$relay = new Relay($db);
$kp = sodium_crypto_sign_keypair();
$pk = Identity::b64uEncode(sodium_crypto_sign_publickey($kp));
$sk = sodium_crypto_sign_secretkey($kp);

[$code, $body] = $relay->handle('GET', '/health', '', '');
assertEq(200, $code, 'health status');
assertEq(true, $body['anonymous'], 'health anonymous');

[$code] = $relay->handle('POST', '/v1/relay', '', '{}');
assertEq(401, $code, 'unsigned request rejected');

$ct = base64_encode(random_bytes(48));
$gcmNonce = base64_encode(random_bytes(12));
[$code, $body] = call($relay, 'POST', '/v1/relay', '', [
    'recipient' => '*', 'room' => 'whispers', 'ciphertext' => $ct, 'nonce' => $gcmNonce, 'ttl_seconds' => 3600,
], $pk, $sk);
assertEq(201, $code, 'broadcast envelope created');
$id = $body['id'];

[$code, $body] = call($relay, 'GET', '/v1/relay', 'room=whispers', null, $pk, $sk);
assertEq(200, $code, 'broadcast fetch');
assertEq(1, count($body['messages']), 'broadcast count');
assertEq($ct, $body['messages'][0]['ciphertext'], 'ciphertext untouched');

$replayNonce = Identity::b64uEncode(random_bytes(12));
[$code, $body] = call($relay, 'POST', '/v1/relay', '', [
    'recipient' => $pk, 'room' => 'whispers', 'ciphertext' => $ct, 'nonce' => $gcmNonce,
], $pk, $sk, $replayNonce);
assertEq(201, $code, 'direct envelope created');
[$code, $body] = call($relay, 'POST', '/v1/relay', '', [
    'recipient' => $pk, 'room' => 'whispers', 'ciphertext' => $ct, 'nonce' => $gcmNonce,
], $pk, $sk, $replayNonce);
assertEq(401, $code, 'replayed nonce rejected');

[$code, $body] = call($relay, 'GET', '/v1/relay', '', null, $pk, $sk);
assertEq(200, $code, 'direct fetch');
assertEq(1, count($body['messages']), 'direct count');
[$code, $body] = call($relay, 'GET', '/v1/relay', '', null, $pk, $sk);
assertEq(0, count($body['messages']), 'direct envelope consumed once');

[$code, $body] = call($relay, 'DELETE', '/v1/relay/' . $id, '', null, $pk, $sk);
assertEq(200, $code, 'sender deletes own envelope');

if ($remote) {
    $db->execute('DELETE FROM relay_messages');
    $db->execute('DELETE FROM nonces');
    $db->execute('DELETE FROM rate_limits');
    $db->execute('DELETE FROM identities');
}
$db->close();
if (!$remote) {
    @unlink($tmp);
    @unlink($tmp . '-wal');
    @unlink($tmp . '-shm');
}
echo "ALL PHP RELAY TESTS PASSED\n";
