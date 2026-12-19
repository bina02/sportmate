import AsyncStorage from "@react-native-async-storage/async-storage";

/**
 * Small values kept on the device (what localStorage held on the web), read
 * synchronously. Everything under the app's prefix is loaded once at start-up by
 * `loadStorage`; writes update memory at once and reach the disk in the background.
 */
const PREFIX = "sportmate.";
const cache = new Map<string, string>();

export async function loadStorage() {
  const keys = (await AsyncStorage.getAllKeys()).filter((k) => k.startsWith(PREFIX));
  const pairs = await AsyncStorage.multiGet(keys);
  for (const [key, value] of pairs) if (value !== null) cache.set(key, value);
}

export const storage = {
  getItem: (key: string): string | null => cache.get(key) ?? null,
  setItem: (key: string, value: string) => {
    cache.set(key, value);
    AsyncStorage.setItem(key, value).catch(() => undefined);
  },
  removeItem: (key: string) => {
    cache.delete(key);
    AsyncStorage.removeItem(key).catch(() => undefined);
  },
};
