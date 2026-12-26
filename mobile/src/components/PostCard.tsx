import React from 'react';
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { api } from '../lib/api';
import type { Identity } from '../lib/identity';
import { theme } from '../theme';
import type { Post } from '../types';

interface Props {
  post: Post;
  identity: Identity;
  onOpen: (post: Post) => void;
  onChanged: () => void;
}

function timeAgo(ts: number): string {
  const s = Math.max(0, Math.floor(Date.now() / 1000) - ts);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}

export function PostCard({ post, identity, onOpen, onChanged }: Props) {
  const [score, setScore] = React.useState(post.score);
  const [voted, setVoted] = React.useState<number>(0);

  const vote = async (value: -1 | 1) => {
    try {
      const next = voted === value ? 0 : value;
      const res = await api.votePost(identity, post.id, next);
      setVoted(next);
      setScore(res.score);
    } catch (e: any) {
      Alert.alert('Could not vote', e.message || 'Try again');
    }
  };

  const remove = () => {
    Alert.alert('Delete this post?', 'Your words will be erased from the database.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: async () => {
          try {
            await api.deletePost(identity, post.id);
            onChanged();
          } catch (e: any) {
            Alert.alert('Delete failed', e.message || 'Try again');
          }
        },
      },
    ]);
  };

  const report = () => {
    Alert.alert('Report', 'Only report illegal content (CSAM, threats, doxxing) or spam.', [
      { text: 'Cancel', style: 'cancel' },
      ...(['csam', 'credible_threat', 'doxxing', 'spam', 'other'] as const).map((reason) => ({
        text: reason.replace('_', ' '),
        style: 'destructive' as const,
        onPress: async () => {
          try {
            await api.reportPost(identity, post.id, reason);
            Alert.alert('Received', 'Thanks. Reports are anonymous and never reveal who filed them.');
          } catch (e: any) {
            Alert.alert('Report failed', e.message || 'Try again');
          }
        },
      })),
    ]);
  };

  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Text style={styles.anon}>anon·{post.author.slice(0, 8)}</Text>
        <Text style={styles.meta}>
          #{post.room} · {timeAgo(post.created_at)}
          {post.edited_at ? ' · edited' : ''}
        </Text>
      </View>
      <Pressable onPress={() => onOpen(post)}>
        <Text style={styles.body}>{post.body}</Text>
      </Pressable>
      <View style={styles.actions}>
        <Pressable style={[styles.pill, voted === 1 && styles.pillActive]} onPress={() => vote(1)}>
          <Text style={styles.pillText}>▲ {score}</Text>
        </Pressable>
        <Pressable style={[styles.pill, voted === -1 && styles.pillActive]} onPress={() => vote(-1)}>
          <Text style={styles.pillText}>▼</Text>
        </Pressable>
        <Pressable style={styles.pill} onPress={() => onOpen(post)}>
          <Text style={styles.pillText}>💬 {post.comment_count}</Text>
        </Pressable>
        <View style={styles.spacer} />
        {post.mine ? (
          <Pressable style={styles.pill} onPress={remove}>
            <Text style={[styles.pillText, { color: theme.danger }]}>Delete</Text>
          </Pressable>
        ) : (
          <Pressable style={styles.pill} onPress={report}>
            <Text style={styles.pillText}>Report</Text>
          </Pressable>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: theme.surface,
    borderRadius: theme.radius,
    borderWidth: 1,
    borderColor: theme.border,
    padding: 14,
    marginBottom: 10,
  },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 },
  anon: { color: theme.accent, fontWeight: '700', fontSize: 13 },
  meta: { color: theme.muted, fontSize: 11 },
  body: { color: theme.text, fontSize: 15, lineHeight: 22 },
  actions: { flexDirection: 'row', alignItems: 'center', marginTop: 12, gap: 8 },
  pill: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    backgroundColor: theme.surfaceAlt,
  },
  pillActive: { backgroundColor: theme.accentSoft },
  pillText: { color: theme.muted, fontSize: 12 },
  spacer: { flex: 1 },
});
