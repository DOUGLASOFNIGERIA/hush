<?php
declare(strict_types=1);

namespace Hush;

/** Ed25519 proof-of-possession verification (ext-sodium), identical to Django. */
final class Identity
{
    public static function b64uEncode(string $bytes): string
    {
        return rtrim(strtr(base64_encode($bytes), '+/', '-_'), '=');
    }

    public static function b64uDecode(string $text): ?string
    {
        $pad = str_repeat('=', (4 - strlen($text) % 4) % 4);
        $raw = base64_decode(strtr($text, '-_', '+/') . $pad, true);
        return $raw === false ? null : $raw;
    }

    public static function canonicalMessage(
        string $ts, string $nonce, string $method, string $fullPath, string $body
    ): string {
        return $ts . '.' . $nonce . '.' . $method . '.' . $fullPath . '.' . hash('sha256', $body);
    }

    public static function verify(
        string $pkB64u, string $sigB64u, string $ts, string $nonce,
        string $method, string $fullPath, string $body
    ): bool {
        $pk = self::b64uDecode($pkB64u);
        $sig = self::b64uDecode($sigB64u);
        if ($pk === null || $sig === null || strlen($pk) !== 32 || strlen($sig) !== 64) {
            return false;
        }
        $msg = self::canonicalMessage($ts, $nonce, $method, $fullPath, $body);
        try {
            return sodium_crypto_sign_verify_detached($sig, $msg, $pk);
        } catch (\Throwable) {
            return false;
        }
    }
}
