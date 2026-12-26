import React from 'react';
import {
  ActivityIndicator,
  Alert,
  Clipboard,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useApp } from '../context';
import { api } from '../lib/api';
import { derivePairKey, decryptText, encryptText } from '../lib/e2ee';
import { theme } from '../theme';
import type { RelayMessage } from '../types';

interface Decrypted {
  id: string;
  sender: string;
  text: string;
  created_at: number;
}

export function WhispersScreen() {
  const { identity } = useApp();
  const [recipient, setRecipient] = React.useState('');
  const [draft, setDraft] = React.useState('');
  const [sending, setSending] = React.useState(false);
  const [loading, setLoading] = React.useState(false);
  const [messages, setMessages] = React.useState<Decrypted[]>([]);

  const loadInbox = React.useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.fetchEnvelopes(identity);
      const out: Decrypted[] = [];
      for (const env of res.messages) {
        try {
          const info = await api.getIdentityInfo(env.sender_pk);
          const key = derivePairKey(
            identity.xSk,
            info.dh_pk,
            env.sender_pk,
            identity.pkB64u,
          );
          out.push({
            id: env.id,
            sender: env.sender_pk.slice(0, 10),
            text: decryptText(key, env.ciphertext, env.nonce_b64),
            created_at: env.created_at,
          });
        } catch {
          // Never expose undecryptable envelopes.
        }
      }
      setMessages(out);
    } catch (e: any) {
      Alert.alert('Inbox unavailable', e.message || 'Check connection');
    } finally {
      setLoading(false);
    }
  }, [identity]);

  const send = async () => {
    const to = recipient.trim();
    const text = draft.trim();
    if (!to || !text || sending) return;
    setSending(true);
    try {
      const info = await api.getIdentityInfo(to);
      const key = derivePairKey(identity.xSk, info.dh_pk, identity.pkB64u, to);
      const { ciphertext, nonce } = await encryptText(key, text);
      await api.sendEnvelope(identity, {
        recipient: to,
        ciphertext,
        nonce,
        ttl_seconds: 86400,
      });
      setDraft('');
      Alert.alert('Encrypted & sent', 'Only the holder of that private key can read it.');
    } catch (e: any) {
      Alert.alert('Could not send', e.message || 'Unknown recipient or connection issue');
    } finally {
      setSending(false);
    }
  };

  return (
    <ScrollView style={styles.root} contentContainerStyle={styles.content}>
      <Text style={styles.title}>Private Whispers</Text>
      <Text style={styles.subtitle}>
        End-to-end encrypted with X25519 + AES-256-GCM. Hush relays only ciphertext and cannot read a word.
      </Text>

      <View style={styles.keyBox}>
        <Text style={styles.label}>YOUR PUBLIC KEY (share to receive)</Text>
        <Text style={styles.key} numberOfLines={2}>{identity.pkB64u}</Text>
        <Pressable style={styles.copyBtn} onPress={() => Clipboard.setString(identity.pkB64u)}>
          <Text style={styles.copyText}>Copy key</Text>
        </Pressable>
      </View>

      <Text style={styles.label}>RECIPIENT PUBLIC KEY</Text>
      <TextInput
        style={styles.input}
        placeholder="Paste their 44-character public key"
        placeholderTextColor={theme.muted}
        value={recipient}
        onChangeText={setRecipient}
        autoCapitalize="none"
        autoCorrect={false}
      />
      <Text style={styles.label}>MESSAGE</Text>
      <TextInput
        style={[styles.input, styles.messageInput]}
        placeholder="Encrypted before it leaves your device..."
        placeholderTextColor={theme.muted}
        value={draft}
        onChangeText={setDraft}
        multiline
        maxLength={2000}
      />
      <Pressable style={[styles.sendBtn, (!recipient || !draft) && { opacity: 0.4 }]} onPress={send}>
        <Text style={styles.sendText}>{sending ? 'Encrypting...' : 'Encrypt & Send'}</Text>
      </Pressable>

      <View style={styles.inboxHeader}>
        <Text style={styles.section}>Inbox</Text>
        <Pressable onPress={loadInbox}>
          <Text style={styles.refresh}>Check for whispers</Text>
        </Pressable>
      </View>
      {loading ? (
        <ActivityIndicator color={theme.accent} />
      ) : messages.length === 0 ? (
        <Text style={styles.empty}>No private whispers waiting.</Text>
      ) : (
        messages.map((m) => (
          <View key={m.id} style={styles.card}>
            <Text style={styles.anon}>from anon·{m.sender}</Text>
            <Text style={styles.msg}>{m.text}</Text>
          </View>
        ))
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  content: { padding: 16, paddingBottom: 48 },
  title: { color: theme.text, fontSize: 24, fontWeight: '800', marginBottom: 6 },
  subtitle: { color: theme.muted, fontSize: 13, lineHeight: 19, marginBottom: 16 },
  keyBox: { backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border, borderRadius: theme.radius, padding: 12, marginBottom: 16 },
  label: { color: theme.muted, fontSize: 11, fontWeight: '700', letterSpacing: 0.6, marginBottom: 6, marginTop: 8 },
  key: { color: theme.accent, fontSize: 12, fontFamily: 'monospace' },
  copyBtn: { alignSelf: 'flex-start', marginTop: 8, backgroundColor: theme.accentSoft, paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8 },
  copyText: { color: theme.accent, fontSize: 12, fontWeight: '700' },
  input: { backgroundColor: theme.surface, borderRadius: 10, borderWidth: 1, borderColor: theme.border, color: theme.text, padding: 12, fontSize: 13 },
  messageInput: { minHeight: 90, textAlignVertical: 'top' },
  sendBtn: { backgroundColor: theme.accent, borderRadius: 10, padding: 14, alignItems: 'center', marginTop: 12 },
  sendText: { color: '#0B0D10', fontWeight: '800' },
  inboxHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 24, marginBottom: 8 },
  section: { color: theme.text, fontSize: 16, fontWeight: '700' },
  refresh: { color: theme.accent, fontSize: 13 },
  empty: { color: theme.muted, fontSize: 13, marginTop: 8 },
  card: { backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border, borderRadius: theme.radius, padding: 14, marginBottom: 10 },
  anon: { color: theme.accent, fontSize: 12, fontWeight: '700', marginBottom: 6 },
  msg: { color: theme.text, fontSize: 15, lineHeight: 21 },
});
