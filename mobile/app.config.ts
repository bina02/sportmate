import type { ExpoConfig } from "expo/config";

// Android draws maps with Google Maps, which needs a key (Maps SDK for Android) at build
// time: set GOOGLE_MAPS_ANDROID_API_KEY in the build environment (see README). iOS uses
// Apple Maps and needs none.
const config: ExpoConfig = {
  "name": "SportMate",
  "slug": "sportmate",
  "version": "0.1.0",
  "orientation": "portrait",
  "icon": "./assets/images/icon.png",
  "scheme": "sportmate",
  "userInterfaceStyle": "dark",
  "backgroundColor": "#0b0d11",
  "ios": {
    "bundleIdentifier": "jp.sportmate.app",
    "supportsTablet": false,
    "infoPlist": {
      "NSLocationWhenInUseUsageDescription": "近くの試合を探したり、会場でチェックインしたりするために現在地を使います。",
      "NSCameraUsageDescription": "チェックイン用のQRコードを読み取るためにカメラを使います。",
      "NSPhotoLibraryUsageDescription": "プロフィールや試合の写真を選ぶために写真ライブラリを使います。"
    }
  },
  "android": {
    "package": "jp.sportmate.app",
    "adaptiveIcon": {
      "backgroundColor": "#1d5bff",
      "foregroundImage": "./assets/images/android-icon-foreground.png",
      "backgroundImage": "./assets/images/android-icon-background.png",
      "monochromeImage": "./assets/images/android-icon-monochrome.png"
    },
    "permissions": [
      "ACCESS_FINE_LOCATION",
      "ACCESS_COARSE_LOCATION",
      "CAMERA"
    ]
  },
  "web": {
    "output": "single",
    "favicon": "./assets/images/favicon.png"
  },
  "plugins": [
    "expo-router",
    [
      "expo-splash-screen",
      {
        "backgroundColor": "#0b0d11",
        "image": "./assets/images/splash-icon.png",
        "imageWidth": 96
      }
    ],
    "expo-secure-store",
    "@react-native-community/datetimepicker",
    [
      "expo-location",
      {
        "locationWhenInUsePermission": "近くの試合を探したり、会場でチェックインしたりするために現在地を使います。"
      }
    ],
    [
      "expo-camera",
      {
        "cameraPermission": "チェックイン用のQRコードを読み取るためにカメラを使います。"
      }
    ],
    [
      "expo-image-picker",
      {
        "photosPermission": "プロフィールや試合の写真を選ぶために写真ライブラリを使います。"
      }
    ],
    [
      "react-native-maps",
      {
        "androidGoogleMapsApiKey": process.env.GOOGLE_MAPS_ANDROID_API_KEY ?? ""
      }
    ]
  ],
  "experiments": {
    "typedRoutes": false,
    "reactCompiler": true
  }
};

// SMS phone verification (React Native Firebase) needs the Firebase project's config
// files: set GOOGLE_SERVICES_JSON (Android) and GOOGLE_SERVICE_INFO_PLIST (iOS) to their
// paths. Without them the app builds and runs, and reports phone verification as unavailable.
const googleServicesJson = process.env.GOOGLE_SERVICES_JSON;
const googleServiceInfoPlist = process.env.GOOGLE_SERVICE_INFO_PLIST;
if (googleServicesJson && googleServiceInfoPlist) {
  config.android = { ...config.android, googleServicesFile: googleServicesJson };
  config.ios = { ...config.ios, googleServicesFile: googleServiceInfoPlist };
  config.plugins = [...(config.plugins ?? []), "@react-native-firebase/app", "@react-native-firebase/auth"];
}
// React Native Firebase is built as static frameworks on iOS.
config.plugins = [...(config.plugins ?? []), ["expo-build-properties", { ios: { useFrameworks: "static" } }]];

export default config;
