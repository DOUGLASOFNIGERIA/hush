module.exports = {
  dependencies: {
    // On Android, system bars are opaque and reserved (edgeToEdgeEnabled=false,
    // windowLayoutInDisplayCutoutMode=never), so no native inset module is needed.
    // This also keeps Windows C++ codegen paths under the 260-char MAX_PATH limit.
    // iOS autolinks react-native-safe-area-context normally for notch / Home Indicator.
    'react-native-safe-area-context': {
      platforms: {
        android: null,
      },
    },
  },
};
