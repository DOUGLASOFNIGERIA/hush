import type { Post, RelayMessage, ServerConfig } from '../types';
import { getServerUrls } from './config';
import type { Identity } from './identity';
import { signRequest } from './identity';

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
  service: 'api' | 'relay',
  method: string,
  path: string,
  body: unknown,
  identity: Identity,
): Promise<T> {
  const urls = await getServerUrls();
  const base = service === 'api' ? urls.api : urls.relay;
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
  const { api: base } = await getServerUrls();
  const url = new URL(path, base + '/');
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
      'api',
      'POST',
      '/v1/posts',
      parentId ? { body, parent_id: parentId } : { body, room },
      identity,
    ),

  editPost: (identity: Identity, id: string, body: string) =>
    signedFetch<{ post: Post }>('api', 'PATCH', `/v1/posts/${id}`, { body }, identity),

  deletePost: (identity: Identity, id: string) =>
    signedFetch<{ deleted: boolean }>('api', 'DELETE', `/v1/posts/${id}`, undefined, identity),

  votePost: (identity: Identity, id: string, value: -1 | 0 | 1) =>
    signedFetch<{ score: number }>('api', 'POST', `/v1/posts/${id}/vote`, { value }, identity),

  reportPost: (identity: Identity, id: string, reason: string) =>
    signedFetch<{ reported: boolean; hidden: boolean }>(
      'api',
      'POST',
      `/v1/posts/${id}/report`,
      { reason },
      identity,
    ),

  myPosts: (identity: Identity) =>
    signedFetch<{ posts: Post[] }>('api', 'GET', '/v1/my/posts', undefined, identity),

  sendEnvelope: (
    identity: Identity,
    payload: {
      recipient: string;
      room?: string;
      ciphertext: string;
      nonce: string;
      ttl_seconds?: number;
    },
  ) => signedFetch<{ id: string; expires_at: number }>('relay', 'POST', '/v1/relay', payload, identity),

  fetchEnvelopes: (identity: Identity, room?: string) =>
    signedFetch<{ messages: RelayMessage[] }>(
      'relay',
      'GET',
      room ? `/v1/relay?room=${encodeURIComponent(room)}` : '/v1/relay',
      undefined,
      identity,
    ),

  deleteEnvelope: (identity: Identity, id: string) =>
    signedFetch<{ deleted: boolean }>('relay', 'DELETE', `/v1/relay/${id}`, undefined, identity),
};
