"""Apply privacy and display-inset hardening to the generated Android project.

Run after `npx expo prebuild --platform android`:
    python scripts/patch_android.py
"""

from __future__ import annotations

from pathlib import Path

import generate_icon

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "mobile" / "android"
RES = ANDROID / "app" / "src" / "main" / "res"

STYLES = """<resources xmlns:tools="http://schemas.android.com/tools">
  <style name="AppTheme" parent="Theme.AppCompat.DayNight.NoActionBar">
    <item name="android:editTextBackground">@drawable/rn_edit_text_material</item>
    <item name="colorPrimary">@color/colorPrimary</item>
    <item name="android:windowBackground">#0B0D10</item>
    <item name="android:statusBarColor">#0B0D10</item>
    <item name="android:navigationBarColor">#0B0D10</item>
    <item name="android:windowLightStatusBar">false</item>
    <item name="android:windowLightNavigationBar" tools:targetApi="27">false</item>
    <item name="android:enforceStatusBarContrast" tools:targetApi="29">false</item>
    <item name="android:enforceNavigationBarContrast" tools:targetApi="29">false</item>
    <item name="android:windowLayoutInDisplayCutoutMode" tools:targetApi="27">never</item>
  </style>
  <style name="Theme.App.SplashScreen" parent="AppTheme">
    <item name="android:windowBackground">@drawable/splashscreen_logo</item>
  </style>
</resources>
"""


def main():
    # 1. Keep content below the status bar / above the gesture nav bar on all Android devices.
    gradle = ANDROID / "gradle.properties"
    text = gradle.read_text(encoding="utf-8")
    text = text.replace("edgeToEdgeEnabled=true", "edgeToEdgeEnabled=false")
    text = text.replace("newArchEnabled=false", "newArchEnabled=true")
    if "edgeToEdgeEnabled=" not in text:
        text += "\nedgeToEdgeEnabled=false\n"
    gradle.write_text(text, encoding="utf-8")

    # 2. Opaque system bars + display-cutout avoidance.
    (RES / "values" / "styles.xml").write_text(STYLES, encoding="utf-8")

    # 3. Manifest hardening.
    manifest = ANDROID / "app" / "src" / "main" / "AndroidManifest.xml"
    xml = manifest.read_text(encoding="utf-8")
    xml = xml.replace('android:allowBackup="true"', 'android:allowBackup="false"')
    if 'android:windowLayoutInDisplayCutoutMode' not in xml:
        xml = xml.replace(
            'android:screenOrientation="portrait">',
            'android:screenOrientation="portrait" '
            'android:windowLayoutInDisplayCutoutMode="never" tools:targetApi="27">',
        )
    # Drop permissions unused by Hush (keeps the privacy surface minimal).
    unwanted = (
        "SYSTEM_ALERT_WINDOW",
        "READ_EXTERNAL_STORAGE",
        "WRITE_EXTERNAL_STORAGE",
        "VIBRATE",
    )
    lines = [
        line for line in xml.splitlines()
        if not any(f'android.permission.{perm}"' in line for perm in unwanted)
    ]
    xml = "\n".join(lines) + "\n"
    # Library manifests inject extra permissions during merge; remove them explicitly.
    for perm in unwanted + ("USE_BIOMETRIC", "USE_FINGERPRINT"):
        tag = f'  <uses-permission android:name="android.permission.{perm}" tools:node="remove"/>\n'
        if tag.strip() not in xml:
            xml = xml.replace("<application ", tag + "  <application ", 1)
    manifest.write_text(xml, encoding="utf-8")

    # Keep Android version in sync with app.json so upgrades install cleanly.
    build_gradle = ANDROID / "app" / "build.gradle"
    gradle_text = build_gradle.read_text(encoding="utf-8")
    import re

    gradle_text = re.sub(r"versionCode \d+", "versionCode 2", gradle_text, count=1)
    gradle_text = re.sub(r'versionName "[^"]+"', 'versionName "1.0.1"', gradle_text, count=1)
    build_gradle.write_text(gradle_text, encoding="utf-8")

    # 4. Branded adaptive + legacy + splash icons for all densities.
    generate_icon.save_all()
    print("Android display/privacy patch applied")


if __name__ == "__main__":
    main()
