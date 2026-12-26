import Constants from 'expo-constants';
import type { Post, RelayMessage, ServerConfig } from '../types';
import type { Identity } from './identity';
import { signRequest } from './identity';

const extra = (Constants.expoConfig?.extra ?? {}) as Record<string, string | undefined>;
export const API_URL = (
  process.env.EXPO_PUBLIC_API_URL ||
  extra.apiUrl ||
  'https://hush-api.onrender.com'
).replace(/\/+$/, '');
export const RELAY_URL = (
  process.env.EXPO_PUBLIC_RELAY_URL ||
  extra.relayUrl ||
  'https://hush-relay.onrender.com'
).replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    detail?: string,
  ) {
    super(detail || code);
  }
}

async function signedFetch<T>(
  base: string,
  method: string,
  path: string,
  body: unknown,
  identity: Identity,
): Promise<T> {
  const url = new URL(path, base + '/');
  const fullPath = url.pathname + url.search;
  const bodyText = body === undefined ? '' : JSON.stringify(body);
  const sigHeaders = await signRequest(identity, method, fullPath, bodyText);
  const response = await fetch(url.toString(), {
    method,
    // No cookies, no credentials, no cache — stateless by design.
    credentials: 'omit',
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...sigHeaders,
    },
    ...(body !== undefined ? { body: bodyText } : {}),
  });
  const text = await response.text();
  let data: any = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {};
  }
  if (!response.ok) {
    throw new ApiError(response.status, data.error || 'request_failed', data.detail);
  }
  return data as T;
}

async function publicFetch<T>(path: string): Promise<T> {
  const url = new URL(path, API_URL + '/');
  const response = await fetch(url.toString(), {
    method: 'GET',
    credentials: 'omit',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new ApiError(response.status, 'request_failed');
  return (await response.json()) as T;
}

export const api = {
  getConfig: () => publicFetch<ServerConfig>('/v1/config'),

  listPosts: (opts: {
    room?: string;
    sort?: 'recent' | 'top';
    before?: number;
    limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (opts.room) q.set('room', opts.room);
    if (opts.sort) q.set('sort', opts.sort);
    if (opts.before) q.set('before', String(opts.before));
    if (opts.limit) q.set('limit', String(opts.limit));
    return publicFetch<{ posts: Post[]; next_before: number | null }>(
      '/v1/posts' + (q.toString() ? '?' + q.toString() : ''),
    );
  },

  getPost: (id: string) => publicFetch<{ post: Post; comments: Post[] }>(`/v1/posts/${id}`),

  getIdentityInfo: (pk: string) =>
    publicFetch<{ pk: string; dh_pk: string }>(`/v1/identities/${pk}`),

  createPost: (identity: Identity, body: string, room: string, parentId?: string) =>
    signedFetch<{ post: Post }>(
      API_URL,
      'POST',
      '/v1/posts',
      parentId ? { body, parent_id: parentId } : { body, room },
      identity,
    ),

  editPost: (identity: Identity, id: string, body: string) =>
    signedFetch<{ post: Post }>(API_URL, 'PATCH', `/v1/posts/${id}`, { body }, identity),

  deletePost: (identity: Identity, id: string) =>
    signedFetch<{ deleted: boolean }>(API_URL, 'DELETE', `/v1/posts/${id}`, undefined, identity),

  votePost: (identity: Identity, id: string, value: -1 | 0 | 1) =>
    signedFetch<{ score: number }>(
      API_URL,
      'POST',
      `/v1/posts/${id}/vote`,
      { value },
      identity,
    ),

  reportPost: (identity: Identity, id: string, reason: string) =>
    signedFetch<{ reported: boolean; hidden: boolean }>(
      API_URL,
      'POST',
      `/v1/posts/${id}/report`,
      { reason },
      identity,
    ),

  myPosts: (identity: Identity) =>
    signedFetch<{ posts: Post[] }>(API_URL, 'GET', '/v1/my/posts', undefined, identity),

  sendEnvelope: (
    identity: Identity,
    payload: {
      recipient: string;
      room?: string;
      ciphertext: string;
      nonce: string;
      ttl_seconds?: number;
    },
  ) => signedFetch<{ id: string; expires_at: number }>(
    RELAY_URL,
    'POST',
    '/v1/relay',
    payload,
    identity,
  ),

  fetchEnvelopes: (identity: Identity, room?: string) =>
    signedFetch<{ messages: RelayMessage[] }>(
      RELAY_URL,
      'GET',
      room ? `/v1/relay?room=${encodeURIComponent(room)}` : '/v1/relay',
      undefined,
      identity,
    ),

  deleteEnvelope: (identity: Identity, id: string) =>
    signedFetch<{ deleted: boolean }>(RELAY_URL, 'DELETE', `/v1/relay/${id}`, undefined, identity),
};
