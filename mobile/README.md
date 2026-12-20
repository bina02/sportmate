# SportMate mobile app (Expo / React Native)

The iOS and Android app of SportMate. It is a port of the web app in `frontend/`: the same
screens, the same look (dark theme, the same colours and copy), and the same API
(`backend/`). The API client, types, hooks and helpers were copied from the web app and
adapted where React Native differs.

## Run it

```bash
cd mobile
npm install
cp .env.example .env        # point EXPO_PUBLIC_WEB_BASE_URL at your backend
npx expo run:ios            # or: npx expo run:android
```

The app uses native modules (maps, camera, Firebase), so it runs in a development build,
not in Expo Go. `npx expo run:*` builds one locally; `eas build --profile development`
builds one in the cloud.

On a phone, `localhost` is the phone itself: use your computer's LAN address
(`http://192.168.x.x:8000`) and start the backend on `0.0.0.0`.

Checks:

```bash
npm run typecheck
npm run lint
```

## Settings

| Variable | When | What |
| --- | --- | --- |
| `EXPO_PUBLIC_WEB_BASE_URL` | run time | The web app's address. Media, share links and QR codes use it. |
| `EXPO_PUBLIC_API_BASE_URL` | run time | The API, if not `${EXPO_PUBLIC_WEB_BASE_URL}/api/v1`. |
| `GOOGLE_MAPS_ANDROID_API_KEY` | build | Google Maps on Android. iOS uses Apple Maps. |
| `GOOGLE_SERVICES_JSON` / `GOOGLE_SERVICE_INFO_PLIST` | build | Paths to the Firebase config files, for SMS phone verification. |

Never commit `.env`, `google-services.json` or `GoogleService-Info.plist`.

## How it differs from the web app

- **Sign in with LINE / Google** opens the provider in an in-app browser
  (`expo-web-browser`). The app asks the server for a flow with `client: "app"`; the
  server marks its `state` with `app.`, and the web callback page
  (`frontend/src/pages/OAuthCallbackPage.tsx`) sends such a sign-in back to the app at
  the app's link, which the app sends as `app_return` and the server carries in the
  `state` (`sportmate://auth/callback/{provider}`, or an `exp://` link in Expo Go). No
  new redirect URI has to be registered with LINE or Google. When LINE's own app does
  the sign-in it comes back to Safari, and the link opens the app from there.
- **Phone verification** uses React Native Firebase (native SMS, no reCAPTCHA). Add the
  app (`jp.sportmate.app`) to the same Firebase project as the web app and download its
  config files.
- **Maps**: `react-native-maps`. Place search uses the phone's geocoder
  (`expo-location`) instead of the Google Places API.
- **Check-in**: the QR code is the same link as on the web, so any phone camera can
  scan it; in the app, 「QRコードを読み取る」 reads it with the camera too.
- **The login token** is kept in the device's secure storage (`expo-secure-store`);
  small settings in AsyncStorage.

## Not done yet

- **Push notifications.** The server sends Web Push only, which a native app cannot
  receive. Native push needs the server to store Expo push tokens and send through
  Expo (or APNs/FCM). Until then 設定 says push is unavailable, and お知らせ updates live
  while the app is open.
- **Universal links / App Links.** Shared game links and QR codes open the web app;
  opening them in the app needs `apple-app-site-association` and `assetlinks.json` on
  the web domain.
- **Store builds.** No `eas.json`, app icons are generated from the web icon, and the
  bundle ID `jp.sportmate.app` is a placeholder to confirm.
