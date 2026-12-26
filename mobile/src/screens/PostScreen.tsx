import React from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { ComposeSheet } from '../components/ComposeSheet';
import { PostCard } from '../components/PostCard';
import { useApp } from '../context';
import { api } from '../lib/api';
import { theme } from '../theme';
import type { Post } from '../types';

export function PostScreen({ postId, onBack }: { postId: string; onBack: () => void }) {
  const { identity, bumpFeed, openPost } = useApp();
  const [post, setPost] = React.useState<Post | null>(null);
  const [comments, setComments] = React.useState<Post[]>([]);
  const [replying, setReplying] = React.useState(false);

  const load = React.useCallback(async () => {
    try {
      const res = await api.getPost(postId);
      setPost(res.post);
      setComments(res.comments);
    } catch {
      setPost(null);
    }
  }, [postId]);

  React.useEffect(() => {
    load();
  }, [load]);

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <Pressable onPress={onBack}>
          <Text style={styles.back}>← Back</Text>
        </Pressable>
        <Text style={styles.title}>Conversation</Text>
        <View style={{ width: 64 }} />
      </View>
      {!post ? (
        <ActivityIndicator color={theme.accent} style={{ marginTop: 40 }} />
      ) : (
        <ScrollView contentContainerStyle={styles.body}>
          <PostCard post={post} identity={identity} onOpen={openPost} onChanged={() => { bumpFeed(); onBack(); }} />
          <Text style={styles.section}>{comments.length} replies</Text>
          {comments.map((c) => (
            <PostCard key={c.id} post={c} identity={identity} onOpen={openPost} onChanged={load} />
          ))}
          <Pressable style={styles.replyBtn} onPress={() => setReplying(true)}>
            <Text style={styles.replyText}>Write an anonymous reply</Text>
          </Pressable>
        </ScrollView>
      )}
      <ComposeSheet
        visible={replying}
        parentId={postId}
        onClose={() => setReplying(false)}
        onPosted={load}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 16, borderBottomWidth: 1, borderColor: theme.border },
  back: { color: theme.accent, fontSize: 15, width: 64 },
  title: { color: theme.text, fontWeight: '700', fontSize: 16 },
  body: { padding: 16, paddingBottom: 40 },
  section: { color: theme.muted, fontSize: 12, marginTop: 10, marginBottom: 10, textTransform: 'uppercase' },
  replyBtn: { backgroundColor: theme.accentSoft, borderRadius: theme.radius, padding: 14, alignItems: 'center', marginTop: 8 },
  replyText: { color: theme.accent, fontWeight: '700' },
});
