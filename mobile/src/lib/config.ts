import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';

const API_KEY = 'hush.config.apiUrl';
const RELAY_KEY = 'hush.config.relayUrl';

const extra = (Constants.expoConfig?.extra ?? {}) as Record<string, string | undefined>;

export const DEFAULT_API_URL = (
  process.env.EXPO_PUBLIC_API_URL || extra.apiUrl || 'https://hush-api.onrender.com'
).replace(/\/+$/, '');
export const DEFAULT_RELAY_URL = (
  process.env.EXPO_PUBLIC_RELAY_URL || extra.relayUrl || 'https://hush-relay.onrender.com'
).replace(/\/+$/, '');

let cached: { api: string; relay: string } | null = null;

export async function getServerUrls(): Promise<{ api: string; relay: string }> {
  if (cached) return cached;
  const [api, relay] = await Promise.all([
    SecureStore.getItemAsync(API_KEY),
    SecureStore.getItemAsync(RELAY_KEY),
  ]);
  cached = {
    api: (api || DEFAULT_API_URL).replace(/\/+$/, ''),
    relay: (relay || DEFAULT_RELAY_URL).replace(/\/+$/, ''),
  };
  return cached;
}

export async function setServerUrls(api: string, relay: string): Promise<void> {
  const cleanApi = api.trim().replace(/\/+$/, '');
  const cleanRelay = relay.trim().replace(/\/+$/, '');
  if (!cleanApi.startsWith('https://') || !cleanRelay.startsWith('https://')) {
    throw new Error('HTTPS is required for both server URLs');
  }
  await SecureStore.setItemAsync(API_KEY, cleanApi);
  await SecureStore.setItemAsync(RELAY_KEY, cleanRelay);
  cached = { api: cleanApi, relay: cleanRelay };
}

export async function resetServerUrls(): Promise<void> {
  await SecureStore.deleteItemAsync(API_KEY);
  await SecureStore.deleteItemAsync(RELAY_KEY);
  cached = { api: DEFAULT_API_URL, relay: DEFAULT_RELAY_URL };
}
