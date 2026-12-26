import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView, useSafeAreaInsets } from './src/lib/safeArea';
import { ComposeSheet } from './src/components/ComposeSheet';
import { AppContext } from './src/context';
import { api } from './src/lib/api';
import { loadIdentity, rotateIdentity, type Identity } from './src/lib/identity';
import { FeedScreen } from './src/screens/FeedScreen';
import { MineScreen } from './src/screens/MineScreen';
import { PostScreen } from './src/screens/PostScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { WhispersScreen } from './src/screens/WhispersScreen';
import { theme } from './src/theme';
import type { Post, ServerConfig } from './src/types';

type Tab = 'feed' | 'whispers' | 'mine' | 'settings';

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: 'feed', label: 'Feed', icon: '◉' },
  { key: 'whispers', label: 'Whispers', icon: '✉' },
  { key: 'mine', label: 'Mine', icon: '◈' },
  { key: 'settings', label: 'Privacy', icon: '⚙' },
];

export default function App() {
  return (
    <SafeAreaProvider>
      <HushApp />
    </SafeAreaProvider>
  );
}

function HushApp() {
  const insets = useSafeAreaInsets();
  const [identity, setIdentity] = React.useState<Identity | null>(null);
  const [config, setConfig] = React.useState<ServerConfig | null>(null);
  const [tab, setTab] = React.useState<Tab>('feed');
  const [feedRoom, setFeedRoom] = React.useState('');
  const [feedVersion, setFeedVersion] = React.useState(0);
  const [composing, setComposing] = React.useState(false);
  const [activePostId, setActivePostId] = React.useState<string | null>(null);

  const refreshConfig = React.useCallback(async () => {
    try {
      setConfig(await api.getConfig());
    } catch {
      // Feed screen displays connection errors; keep last known config.
    }
  }, []);

  React.useEffect(() => {
    loadIdentity().then((id) => {
      setIdentity(id);
      refreshConfig();
    });
  }, [refreshConfig]);

  const bumpFeed = React.useCallback(() => setFeedVersion((v) => v + 1), []);
  const openPost = React.useCallback((post: Post) => setActivePostId(post.id), []);
  const rotateId = React.useCallback(async () => {
    const id = await rotateIdentity();
    setIdentity(id);
    setActivePostId(null);
    bumpFeed();
  }, [bumpFeed]);

  if (!identity) {
    return (
      <SafeAreaView style={styles.boot} edges={['top', 'bottom']}>
        <StatusBar barStyle="light-content" />
        <ActivityIndicator color={theme.accent} size="large" />
        <Text style={styles.bootText}>Hush</Text>
      </SafeAreaView>
    );
  }

  const ctx = {
    identity,
    config,
    refreshConfig,
    openPost,
    feedRoom,
    setFeedRoom,
    feedVersion,
    bumpFeed,
    rotateId,
  };

  return (
    <AppContext.Provider value={ctx}>
      <SafeAreaView style={styles.root} edges={['top']}>
        <StatusBar barStyle="light-content" />
        {activePostId ? (
          <PostScreen postId={activePostId} onBack={() => setActivePostId(null)} />
        ) : (
          <View style={styles.body}>
            {tab === 'feed' && <FeedScreen />}
            {tab === 'whispers' && <WhispersScreen />}
            {tab === 'mine' && <MineScreen />}
            {tab === 'settings' && <SettingsScreen />}
            {tab === 'feed' && (
              <Pressable style={styles.fab} onPress={() => setComposing(true)}>
                <Text style={styles.fabText}>+</Text>
              </Pressable>
            )}
          </View>
        )}
        <View
          style={[
            styles.tabs,
            { paddingBottom: Math.max(insets.bottom, 8) },
          ]}
        >
          {TABS.map((t) => (
            <Pressable
              key={t.key}
              style={[styles.tab, tab === t.key && styles.tabActive]}
              onPress={() => { setActivePostId(null); setTab(t.key); }}
            >
              <Text style={[styles.tabIcon, tab === t.key && styles.tabIconActive]}>{t.icon}</Text>
              <Text style={[styles.tabLabel, tab === t.key && styles.tabLabelActive]}>{t.label}</Text>
            </Pressable>
          ))}
        </View>
      </SafeAreaView>
      <ComposeSheet
        visible={composing}
        onClose={() => setComposing(false)}
        onPosted={refreshConfig}
      />
    </AppContext.Provider>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.bg },
  boot: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.bg },
  bootText: { color: theme.text, fontSize: 22, fontWeight: '800', marginTop: 16 },
  body: { flex: 1 },
  fab: {
    position: 'absolute',
    right: 18,
    bottom: 18,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: theme.accent,
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 4,
  },
  fabText: { color: '#0B0D10', fontSize: 30, fontWeight: '700', lineHeight: 34 },
  tabs: { flexDirection: 'row', borderTopWidth: 1, borderColor: theme.border, backgroundColor: theme.surface },
  tab: { flex: 1, alignItems: 'center', paddingVertical: 10 },
  tabActive: { backgroundColor: theme.accentSoft },
  tabIcon: { color: theme.muted, fontSize: 18 },
  tabIconActive: { color: theme.accent },
  tabLabel: { color: theme.muted, fontSize: 10, marginTop: 3 },
  tabLabelActive: { color: theme.accent, fontWeight: '700' },
});
