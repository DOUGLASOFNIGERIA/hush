import React from 'react';
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { PostCard } from '../components/PostCard';
import { useApp } from '../context';
import { api } from '../lib/api';
import { theme } from '../theme';
import type { Post } from '../types';

export function FeedScreen() {
  const { identity, config, feedRoom, setFeedRoom, openPost, feedVersion } = useApp();
  const [sort, setSort] = React.useState<'recent' | 'top'>('recent');
  const [posts, setPosts] = React.useState<Post[]>([]);
  const [before, setBefore] = React.useState<number | undefined>();
  const [loading, setLoading] = React.useState(true);
  const [refreshing, setRefreshing] = React.useState(false);
  const [error, setError] = React.useState('');

  const load = React.useCallback(
    async (cursor?: number, append = false) => {
      try {
        const res = await api.listPosts({
          room: feedRoom || undefined,
          sort,
          before: cursor,
          limit: 20,
        });
        setPosts((prev) => (append ? [...prev, ...res.posts] : res.posts));
        setBefore(res.next_before ?? undefined);
        setError('');
      } catch (e: any) {
        setError(e.message || 'Cannot reach Hush server');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [feedRoom, sort],
  );

  React.useEffect(() => {
    setLoading(true);
    setBefore(undefined);
    load(undefined, false);
  }, [load, feedVersion]);

  const refresh = () => {
    setRefreshing(true);
    load(undefined, false);
  };

  return (
    <View style={styles.root}>
      <View style={styles.topBar}>
        <Text style={styles.title}>Hush</Text>
        <Pressable
          style={[styles.sortBtn, sort === 'recent' && styles.sortActive]}
          onPress={() => setSort('recent')}
        >
          <Text style={styles.sortText}>Recent</Text>
        </Pressable>
        <Pressable
          style={[styles.sortBtn, sort === 'top' && styles.sortActive]}
          onPress={() => setSort('top')}
        >
          <Text style={styles.sortText}>Top</Text>
        </Pressable>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.rooms}>
        <Pressable
          style={[styles.chip, feedRoom === '' && styles.chipActive]}
          onPress={() => setFeedRoom('')}
        >
          <Text style={styles.chipText}>All</Text>
        </Pressable>
        {(config?.rooms || []).map((r) => (
          <Pressable
            key={r.slug}
            style={[styles.chip, feedRoom === r.slug && styles.chipActive]}
            onPress={() => setFeedRoom(r.slug)}
          >
            <Text style={styles.chipText}>#{r.slug}</Text>
          </Pressable>
        ))}
      </ScrollView>
      {error ? (
        <View style={styles.center}>
          <Text style={styles.error}>{error}</Text>
          <Pressable style={styles.retry} onPress={refresh}>
            <Text style={styles.retryText}>Retry</Text>
          </Pressable>
        </View>
      ) : loading ? (
        <ActivityIndicator color={theme.accent} style={styles.center} />
      ) : (
        <FlatList
          data={posts}
          keyExtractor={(p) => p.id}
          contentContainerStyle={styles.list}
          renderItem={({ item }) => (
            <PostCard
              post={item}
              identity={identity}
              onOpen={openPost}
              onChanged={refresh}
            />
          )}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={refresh} />}
          onEndReached={() => before && load(before, true)}
          onEndReachedThreshold={0.5}
          ListEmptyComponent={
            <View style={styles.center}>
              <Text style={styles.empty}>Silence so far. Be the first to speak.</Text>
            </View>
          }
          ListFooterComponent={
            before ? <ActivityIndicator color={theme.muted} style={{ marginVertical: 12 }} /> : undefined
          }
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  topBar: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingTop: 14, paddingBottom: 8 },
  title: { color: theme.text, fontSize: 26, fontWeight: '800', flex: 1 },
  sortBtn: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, marginLeft: 6, backgroundColor: theme.surface },
  sortActive: { backgroundColor: theme.accentSoft },
  sortText: { color: theme.muted, fontSize: 12, fontWeight: '600' },
  rooms: { paddingHorizontal: 16, paddingBottom: 10, maxHeight: 46 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, backgroundColor: theme.surface, marginRight: 8, borderWidth: 1, borderColor: theme.border },
  chipActive: { backgroundColor: theme.accentSoft, borderColor: theme.accent },
  chipText: { color: theme.muted, fontSize: 12 },
  list: { paddingHorizontal: 16, paddingBottom: 32 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  error: { color: theme.danger, textAlign: 'center', marginBottom: 12 },
  empty: { color: theme.muted, textAlign: 'center' },
  retry: { backgroundColor: theme.surfaceAlt, paddingHorizontal: 18, paddingVertical: 10, borderRadius: 10 },
  retryText: { color: theme.text },
});
