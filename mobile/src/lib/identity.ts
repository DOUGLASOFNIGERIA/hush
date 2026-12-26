import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import { ed25519, x25519 } from '@noble/curves/ed25519.js';
import { sha256 } from '@noble/hashes/sha2.js';
import {
  base64UrlToBytes,
  bytesToBase64Url,
  bytesToHex,
  utf8ToBytes,
} from './encoding';

const STORAGE_KEY = 'hush.identity.v1';
// Device-only storage: excluded from iCloud / Google Backup, contributes zero
// to any cross-device identifier or cloud-linked identity.
const ACCESSIBILITY = SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY;

export interface Identity {
  edSk: Uint8Array;
  edPk: Uint8Array;
  xSk: Uint8Array;
  xPk: Uint8Array;
  pkB64u: string;
  dhB64u: string;
  publicTag: string;
}

interface StoredIdentity {
  edSk: string;
  xSk: string;
  createdAt: number;
}

function makeIdentity(edSk: Uint8Array, xSk: Uint8Array): Identity {
  const edPk = ed25519.getPublicKey(edSk);
  const xPk = x25519.getPublicKey(xSk);
  const pkB64u = bytesToBase64Url(edPk);
  return {
    edSk,
    edPk,
    xSk,
    xPk,
    pkB64u,
    dhB64u: bytesToBase64Url(xPk),
    publicTag: pkB64u.slice(0, 8),
  };
}

/** Load the local anonymous identity, or generate a fresh one on first launch. */
export async function loadIdentity(): Promise<Identity> {
  const raw = await SecureStore.getItemAsync(STORAGE_KEY, {
    keychainAccessible: ACCESSIBILITY,
  });
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as StoredIdentity;
      return makeIdentity(
        base64UrlToBytes(parsed.edSk),
        base64UrlToBytes(parsed.xSk),
      );
    } catch {
      // Corrupted local key material: generate a new identity.
    }
  }
  return rotateIdentity();
}

/** Burn the current identity forever and become a brand-new anonymous person. */
export async function rotateIdentity(): Promise<Identity> {
  const edSk = await Crypto.getRandomBytesAsync(32);
  const xSk = await Crypto.getRandomBytesAsync(32);
  const stored: StoredIdentity = {
    edSk: bytesToBase64Url(edSk),
    xSk: bytesToBase64Url(xSk),
    createdAt: Date.now(),
  };
  await SecureStore.setItemAsync(STORAGE_KEY, JSON.stringify(stored), {
    keychainAccessible: ACCESSIBILITY,
  });
  return makeIdentity(edSk, xSk);
}

/** Sign a request with Ed25519 proof-of-possession; never sends the private key. */
export async function signRequest(
  identity: Identity,
  method: string,
  fullPath: string,
  bodyText: string,
): Promise<Record<string, string>> {
  const ts = String(Math.floor(Date.now() / 1000));
  const nonce = bytesToBase64Url(await Crypto.getRandomBytesAsync(12));
  const bodyHash = bytesToHex(sha256(utf8ToBytes(bodyText)));
  const message = utf8ToBytes(`${ts}.${nonce}.${method}.${fullPath}.${bodyHash}`);
  const sig = ed25519.sign(message, identity.edSk);
  return {
    'X-Hush-Id': identity.pkB64u,
    'X-Hush-Ts': ts,
    'X-Hush-Nonce': nonce,
    'X-Hush-Sig': bytesToBase64Url(sig),
    'X-Hush-Dh': identity.dhB64u,
  };
}
