// Default (iOS / TypeScript) implementation; Metro picks safeArea.android.tsx on Android.
export {
  SafeAreaProvider,
  SafeAreaView,
  useSafeAreaInsets,
} from 'react-native-safe-area-context';
export type { EdgeInsets } from 'react-native-safe-area-context';
