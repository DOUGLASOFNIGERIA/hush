import React from 'react';
import { Alert, Clipboard, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useApp } from '../context';
import { API_URL, RELAY_URL } from '../lib/api';
import { theme } from '../theme';

export function SettingsScreen() {
  const { identity, config, rotateId } = useApp();

  const confirmBurn = () => {
    Alert.alert(
      'Burn this identity?',
      'Your local keypair is destroyed. Your existing posts stay online but can no longer be edited or deleted by this device. There is no recovery.',
      [
        { text: 'Keep it', style: 'cancel' },
        {
          text: 'Burn identity',
          style: 'destructive',
          onPress: () => rotateId().then(() => Alert.alert('Fresh start', 'You are now a new anonymous person.')),
        },
      ],
    );
  };

  return (
    <ScrollView style={styles.root} contentContainerStyle={styles.content}>
      <Text style={styles.title}>Privacy & Control</Text>
      <View style={styles.card}>
        <Text style={styles.cardTitle}>How Hush protects you</Text>
        {[
          'No sign-up, no email, no phone number, no username.',
          'Identity keypair lives only in your device keystore and is never backed up to cloud storage.',
          'Every write is signed on-device with Ed25519; servers never see your private key.',
          'No IP addresses, user agents, cookies, or analytics are stored.',
          'Private Whispers are end-to-end encrypted; the relay stores ciphertext only.',
          'No permissions requested — no camera, contacts, location, or microphone.',
        ].map((line) => (
          <Text key={line} style={styles.bullet}>• {line}</Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Your anonymous public key</Text>
        <Text style={styles.key}>{identity.pkB64u}</Text>
        <Pressable style={styles.btn} onPress={() => Clipboard.setString(identity.pkB64u)}>
          <Text style={styles.btnText}>Copy public key</Text>
        </Pressable>
        <Pressable style={[styles.btn, styles.danger]} onPress={confirmBurn}>
          <Text style={[styles.btnText, { color: theme.danger }]}>Burn identity & start fresh</Text>
        </Pressable>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Servers</Text>
        <Text style={styles.meta}>API: {API_URL}</Text>
        <Text style={styles.meta}>Relay: {RELAY_URL}</Text>
        <Text style={styles.meta}>Version: {config?.version || '1.0.0'} · Schema v1</Text>
      </View>

      <Text style={styles.footer}>
        Freedom of expression is the default. Illegal content (CSAM, credible threats, doxxing) can be reported anonymously and is removed to comply with the law.
      </Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  content: { padding: 16, paddingBottom: 48 },
  title: { color: theme.text, fontSize: 24, fontWeight: '800', marginBottom: 14 },
  card: { backgroundColor: theme.surface, borderWidth: 1, borderColor: theme.border, borderRadius: theme.radius, padding: 14, marginBottom: 12 },
  cardTitle: { color: theme.text, fontSize: 15, fontWeight: '700', marginBottom: 10 },
  bullet: { color: theme.muted, fontSize: 13, lineHeight: 20, marginBottom: 6 },
  key: { color: theme.accent, fontSize: 11, fontFamily: 'monospace', marginBottom: 10 },
  btn: { backgroundColor: theme.surfaceAlt, borderRadius: 10, padding: 12, alignItems: 'center', marginTop: 8 },
  btnText: { color: theme.text, fontWeight: '600', fontSize: 14 },
  danger: { borderWidth: 1, borderColor: theme.danger },
  meta: { color: theme.muted, fontSize: 12, lineHeight: 19 },
  footer: { color: theme.muted, fontSize: 11, lineHeight: 17, textAlign: 'center', marginTop: 8 },
});
