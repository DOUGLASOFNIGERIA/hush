import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';

const MANUAL_API_KEY = 'hush.config.apiUrl';
const MANUAL_RELAY_KEY = 'hush.config.relayUrl';
const DISCOVERED_KEY = 'hush.config.discovered';

// Public, static endpoint directory on GitHub. Updated automatically when a
// temporary tunnel rotates, so installed apps recover without a reinstall.
export const DISCOVERY_URL =
  'https://raw.githubusercontent.com/DOUGLASOFNIGERIA/hush/main/endpoints.json';

const extra = (Constants.expoConfig?.extra ?? {}) as Record<string, string | undefined>;

export const DEFAULT_API_URL = (
  process.env.EXPO_PUBLIC_API_URL || extra.apiUrl || 'https://hush-rho-eight.vercel.app'
).replace(/\/+$/, '');
export const DEFAULT_RELAY_URL = (
  process.env.EXPO_PUBLIC_RELAY_URL || extra.relayUrl || 'https://hush-rho-eight.vercel.app'
).replace(/\/+$/, '');

export interface ServerUrls {
  api: string;
  relay: string;
}

interface Discovered extends ServerUrls {
  updated_at: number;
}

const TTL_MS = 5 * 60 * 1000;
let cached: ServerUrls | null = null;
let cachedAt = 0;

function validHttps(url: unknown): url is string {
  return typeof url === 'string' && url.startsWith('https://') && url.length > 12;
}

async function discover(): Promise<ServerUrls | null> {
  try {
    const res: Response = await Promise.race([
      fetch(DISCOVERY_URL, { credentials: 'omit', cache: 'no-store' }),
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error('timeout')), 5000)),
    ]);
    if (!res.ok) return null;
    const data = (await res.json()) as Record<string, unknown>;
    if (!validHttps(data.api) || !validHttps(data.relay)) return null;
    const found = {
      api: data.api.replace(/\/+$/, ''),
      relay: data.relay.replace(/\/+$/, ''),
    };
    const stored: Discovered = { ...found, updated_at: Date.now() };
    await SecureStore.setItemAsync(DISCOVERED_KEY, JSON.stringify(stored));
    return found;
  } catch {
    return null;
  }
}

export async function getServerUrls(forceRefresh = false): Promise<ServerUrls> {
  // Manual override always wins.
  const [manualApi, manualRelay] = await Promise.all([
    SecureStore.getItemAsync(MANUAL_API_KEY),
    SecureStore.getItemAsync(MANUAL_RELAY_KEY),
  ]);
  if (manualApi || manualRelay) {
    return {
      api: (manualApi || DEFAULT_API_URL).replace(/\/+$/, ''),
      relay: (manualRelay || DEFAULT_RELAY_URL).replace(/\/+$/, ''),
    };
  }

  if (!forceRefresh && cached && Date.now() - cachedAt < TTL_MS) {
    return cached;
  }

  const discovered = await discover();
  if (discovered) {
    cached = discovered;
    cachedAt = Date.now();
    return discovered;
  }

  // Offline / discovery unavailable: use last known discovered endpoints, then build defaults.
  const raw = await SecureStore.getItemAsync(DISCOVERED_KEY);
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as Discovered;
      if (validHttps(parsed.api) && validHttps(parsed.relay)) {
        cached = { api: parsed.api, relay: parsed.relay };
        cachedAt = Date.now();
        return cached;
      }
    } catch {
      // ignore malformed cache
    }
  }
  cached = { api: DEFAULT_API_URL, relay: DEFAULT_RELAY_URL };
  cachedAt = Date.now();
  return cached;
}

export function invalidateServerCache(): void {
  cached = null;
  cachedAt = 0;
}

export async function setServerUrls(api: string, relay: string): Promise<void> {
  const cleanApi = api.trim().replace(/\/+$/, '');
  const cleanRelay = relay.trim().replace(/\/+$/, '');
  if (!validHttps(cleanApi) || !validHttps(cleanRelay)) {
    throw new Error('HTTPS is required for both server URLs');
  }
  await SecureStore.setItemAsync(MANUAL_API_KEY, cleanApi);
  await SecureStore.setItemAsync(MANUAL_RELAY_KEY, cleanRelay);
  cached = { api: cleanApi, relay: cleanRelay };
  cachedAt = Date.now();
}

export async function resetServerUrls(): Promise<void> {
  await SecureStore.deleteItemAsync(MANUAL_API_KEY);
  await SecureStore.deleteItemAsync(MANUAL_RELAY_KEY);
  await SecureStore.deleteItemAsync(DISCOVERED_KEY);
  invalidateServerCache();
}
