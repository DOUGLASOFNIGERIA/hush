import React from 'react';
import { ActivityIndicator, FlatList, RefreshControl, StyleSheet, Text, View } from 'react-native';
import { PostCard } from '../components/PostCard';
import { useApp } from '../context';
import { api } from '../lib/api';
import { theme } from '../theme';
import type { Post } from '../types';

export function MineScreen() {
  const { identity, openPost, bumpFeed } = useApp();
  const [posts, setPosts] = React.useState<Post[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [refreshing, setRefreshing] = React.useState(false);

  const load = React.useCallback(async () => {
    try {
      const res = await api.myPosts(identity);
      setPosts(res.posts);
    } catch {
      setPosts([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [identity]);

  React.useEffect(() => {
    load();
  }, [load]);

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <Text style={styles.title}>Your Voice</Text>
        <Text style={styles.tag}>anon·{identity.publicTag}</Text>
      </View>
      <Text style={styles.note}>
        Your identity is {identity.publicTag}. It is a random local keypair — not a name, email, or phone number.
      </Text>
      {loading ? (
        <ActivityIndicator color={theme.accent} style={{ marginTop: 30 }} />
      ) : (
        <FlatList
          data={posts}
          keyExtractor={(p) => p.id}
          contentContainerStyle={styles.list}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
          renderItem={({ item }) => (
            <PostCard post={item} identity={identity} onOpen={openPost} onChanged={() => { bumpFeed(); load(); }} />
          )}
          ListEmptyComponent={<Text style={styles.empty}>You haven't posted with this identity yet.</Text>}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingTop: 16 },
  title: { color: theme.text, fontSize: 24, fontWeight: '800' },
  tag: { color: theme.accent, fontFamily: 'monospace', fontSize: 13 },
  note: { color: theme.muted, fontSize: 12, lineHeight: 18, paddingHorizontal: 16, paddingVertical: 12 },
  list: { paddingHorizontal: 16, paddingBottom: 32 },
  empty: { color: theme.muted, textAlign: 'center', marginTop: 32 },
});
