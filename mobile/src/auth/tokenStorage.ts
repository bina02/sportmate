import * as SecureStore from "expo-secure-store";

// The access token is kept in the Keychain (iOS) / Keystore (Android). Requests read it
// synchronously, so it is loaded into memory once at start-up by `loadToken`.
const KEY = "sportmate.accessToken";
let token: string | null = null;

export async function loadToken() {
  token = await SecureStore.getItemAsync(KEY).catch(() => null);
}

export const tokenStorage = {
  get: () => token,
  set: (value: string) => {
    token = value;
    SecureStore.setItemAsync(KEY, value).catch(() => undefined);
  },
  clear: () => {
    token = null;
    SecureStore.deleteItemAsync(KEY).catch(() => undefined);
  },
};
