import { createContext, useContext } from 'react';
import type { Identity } from './lib/identity';
import type { Post, ServerConfig } from './types';

export interface AppContextValue {
  identity: Identity;
  config: ServerConfig | null;
  refreshConfig: () => Promise<void>;
  openPost: (post: Post) => void;
  feedRoom: string;
  setFeedRoom: (slug: string) => void;
  feedVersion: number;
  bumpFeed: () => void;
  rotateId: () => Promise<void>;
}

export const AppContext = createContext<AppContextValue | null>(null);

export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error('AppContext missing');
  return value;
}
