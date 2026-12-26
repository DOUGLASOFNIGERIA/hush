import * as Crypto from 'expo-crypto';
import { x25519 } from '@noble/curves/ed25519.js';
import { hkdf } from '@noble/hashes/hkdf.js';
import { sha256 } from '@noble/hashes/sha2.js';
import { gcm } from '@noble/ciphers/aes.js';
import { base64ToBytes, base64UrlToBytes, bytesToBase64, utf8ToBytes } from './encoding';

const HKDF_SALT = utf8ToBytes('hush-e2ee-v1');

/** Derive a pairwise AES-256 key from X25519 DH. Only the two endpoints hold it. */
export function derivePairKey(
  xSk: Uint8Array,
  recipientDhB64u: string,
  senderPkB64u: string,
  recipientPkB64u: string,
): Uint8Array {
  const shared = x25519.getSharedSecret(xSk, base64UrlToBytes(recipientDhB64u));
  const info = utf8ToBytes([senderPkB64u, recipientPkB64u].sort().join(':'));
  return hkdf(sha256, shared, HKDF_SALT, info, 32);
}

export async function encryptText(
  key: Uint8Array,
  plaintext: string,
): Promise<{ ciphertext: string; nonce: string }> {
  const nonce = await Crypto.getRandomBytesAsync(12);
  const cipher = gcm(key, nonce).encrypt(utf8ToBytes(plaintext));
  return { ciphertext: bytesToBase64(cipher), nonce: bytesToBase64(nonce) };
}

export function decryptText(key: Uint8Array, ciphertext: string, nonce: string): string {
  const plain = gcm(key, base64ToBytes(nonce)).decrypt(base64ToBytes(ciphertext));
  return new TextDecoder().decode(plain);
}
