# Mobile display, insets & branding

## Display cutouts, status bar and gesture navigation

Android devices with punch-hole speakers or gesture navigation (e.g. itel A80) can overlay
content when edge-to-edge is enabled with transparent system bars. Hush prevents this with
three layered controls:

1. **Android window configuration** (`scripts/patch_android.py`):
   - `edgeToEdgeEnabled=false` — the window fits inside system bars.
   - Opaque `statusBarColor` / `navigationBarColor` = `#0B0D10`, light icons.
   - `windowLayoutInDisplayCutoutMode="never"` on the Activity — content never enters the
     speaker/camera cutout area.
   - `android:allowBackup="false"`, `INTERNET` as the only runtime permission.
2. **JS safe-area bridge** (`mobile/src/lib/safeArea.*.tsx`):
   - iOS uses `react-native-safe-area-context` for notch, Dynamic Island and Home Indicator insets.
   - Android uses deterministic zero-inset layout because the system bars are opaque and reserved.
   - The custom bottom navigation bar applies `Math.max(insets.bottom, 8)` bottom padding so
     tabs never sit underneath the Android gesture bar or iOS Home Indicator.
3. **Compose modal** also uses the platform safe-area view.

## App icon & splash

`scripts/generate_icon.py` generates a single Hush brand (speech bubble + whisper waves,
periwinkle on charcoal) for:

- `mobile/assets/icon.png` (1024², iOS / general)
- `mobile/assets/adaptive-icon.png` (mark inside Android's 66% adaptive safe zone)
- `mobile/assets/splash-icon.png`
- Android adaptive XML (`mipmap-anydpi-v26`) + legacy `ic_launcher.png` / `ic_launcher_round.png`
  for all five mipmap densities + branded splash drawables.

## Rebuilding after `expo prebuild`

```bash
cd mobile
npx expo prebuild --platform android
cd ..
python scripts/patch_android.py
cd mobile/android
./gradlew assembleRelease
```

`patch_android.py` re-applies the display/privacy manifest and theme settings, refreshes icons,
and keeps `versionCode`/`versionName` aligned with `app.json`.

## iOS

`app.json` defines the iOS bundle identifier, branded `icon`, `UIStatusBarStyleLightContent`,
and tablet support. `react-native-safe-area-context` is autolinked on iOS (excluded only on
Android via `mobile/react-native.config.js`). Build an IPA with `eas build --platform ios`
or `npx expo prebuild --platform ios` + Xcode on macOS.

## Server endpoints

Users can change API/Relay HTTPS URLs at runtime in **Privacy → Servers** without rebuilding,
which also makes the app self-hostable and resilient to endpoint changes.
