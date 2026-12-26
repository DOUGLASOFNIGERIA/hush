export interface Room {
  slug: string;
  title: string;
  description: string;
}

export interface Post {
  id: string;
  room: string;
  parent_id: string | null;
  author: string;
  body: string;
  created_at: number;
  edited_at: number | null;
  score: number;
  reports: number;
  comment_count: number;
  mine: boolean;
}

export interface ServerConfig {
  version: string;
  rooms: Room[];
  limits: {
    post_max_chars: number;
    comment_max_chars: number;
    min_post_interval_s: number;
    writes_per_minute: number;
  };
  privacy: {
    accounts: boolean;
    ip_logging: boolean;
    analytics: boolean;
    cookies: boolean;
    e2ee_relay: boolean;
  };
  relay_url: string;
}

export interface RelayMessage {
  id: string;
  sender_pk: string;
  recipient_pk: string;
  room_slug: string;
  ciphertext: string;
  nonce_b64: string;
  created_at: number;
  expires_at: number;
}
