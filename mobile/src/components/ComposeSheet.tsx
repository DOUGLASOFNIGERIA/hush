import React from 'react';
import {
  Alert,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from '../lib/safeArea';
import { useApp } from '../context';
import { api, ApiError } from '../lib/api';
import { theme } from '../theme';

interface Props {
  visible: boolean;
  onClose: () => void;
  parentId?: string;
  defaultRoom?: string;
  onPosted: () => void;
}

export function ComposeSheet({ visible, onClose, parentId, defaultRoom, onPosted }: Props) {
  const { identity, config, feedRoom, bumpFeed } = useApp();
  const [body, setBody] = React.useState('');
  const [room, setRoom] = React.useState(defaultRoom || feedRoom || 'free-speech');
  const [sending, setSending] = React.useState(false);

  React.useEffect(() => {
    if (visible) {
      setBody('');
      setRoom(defaultRoom || feedRoom || 'free-speech');
    }
  }, [visible, defaultRoom, feedRoom]);

  const maxChars = parentId
    ? config?.limits.comment_max_chars || 1000
    : config?.limits.post_max_chars || 2000;

  const submit = async () => {
    const text = body.trim();
    if (!text || sending) return;
    setSending(true);
    try {
      await api.createPost(identity, text, room, parentId);
      setBody('');
      bumpFeed();
      onPosted();
      onClose();
    } catch (e: any) {
      const msg = e instanceof ApiError ? e.message : 'Could not publish. Check your connection.';
      Alert.alert('Not published', msg);
    } finally {
      setSending(false);
    }
  };

  return (
    <Modal visible={visible} animationType="slide" presentationStyle="pageSheet" onRequestClose={onClose}>
      <SafeAreaView style={styles.root} edges={['top', 'bottom']}>
        <View style={styles.header}>
          <Pressable onPress={onClose}>
            <Text style={styles.cancel}>Cancel</Text>
          </Pressable>
          <Text style={styles.title}>{parentId ? 'Reply anonymously' : 'Speak freely'}</Text>
          <Pressable onPress={submit} disabled={sending || !body.trim()}>
            <Text style={[styles.post, (sending || !body.trim()) && styles.postDisabled]}>
              {sending ? '...' : 'Post'}
            </Text>
          </Pressable>
        </View>
        {!parentId && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.rooms}>
            {(config?.rooms || []).map((r) => (
              <Pressable
                key={r.slug}
                style={[styles.chip, room === r.slug && styles.chipActive]}
                onPress={() => setRoom(r.slug)}
              >
                <Text style={styles.chipText}>#{r.slug}</Text>
              </Pressable>
            ))}
          </ScrollView>
        )}
        <TextInput
          style={styles.input}
          placeholder={parentId ? 'Add your voice...' : 'Say anything. No name required.'}
          placeholderTextColor={theme.muted}
          value={body}
          onChangeText={setBody}
          multiline
          autoFocus
          maxLength={maxChars}
          textAlignVertical="top"
        />
        <View style={styles.footer}>
          <Text style={styles.hint}>No account · No IP stored · Signed locally on your device</Text>
          <Text style={styles.count}>{body.length}/{maxChars}</Text>
        </View>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', padding: 16, borderBottomWidth: 1, borderColor: theme.border },
  title: { color: theme.text, fontWeight: '700', fontSize: 16 },
  cancel: { color: theme.muted, fontSize: 15 },
  post: { color: theme.accent, fontWeight: '700', fontSize: 16 },
  postDisabled: { opacity: 0.4 },
  rooms: { paddingHorizontal: 16, paddingVertical: 10, maxHeight: 44 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: theme.surface, marginRight: 8, borderWidth: 1, borderColor: theme.border },
  chipActive: { backgroundColor: theme.accentSoft, borderColor: theme.accent },
  chipText: { color: theme.muted, fontSize: 12 },
  input: { flex: 1, color: theme.text, fontSize: 16, lineHeight: 24, padding: 16 },
  footer: { padding: 16, borderTopWidth: 1, borderColor: theme.border, flexDirection: 'row', justifyContent: 'space-between' },
  hint: { color: theme.muted, fontSize: 11, flex: 1 },
  count: { color: theme.muted, fontSize: 11, marginLeft: 8 },
});
