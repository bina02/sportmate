import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider } from "../auth/AuthProvider";
import { loadToken } from "../auth/tokenStorage";
import { useLiveEvents } from "../hooks/useLiveEvents";
import { loadStorage } from "../lib/storage";
import { PhoneVerificationProvider } from "../phone/PhoneVerification";
import { C } from "../ui/theme";

SplashScreen.preventAutoHideAsync().catch(() => undefined);

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1 } } });

/** Keeps the live connection open on every screen while signed in. */
function LiveEvents() {
  useLiveEvents();
  return null;
}

export default function RootLayout() {
  // The token and the device's saved values are read once, before the first screen.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    Promise.all([loadToken(), loadStorage()])
      .catch(() => undefined)
      .finally(() => {
        setReady(true);
        SplashScreen.hideAsync().catch(() => undefined);
      });
  }, []);
  if (!ready) return null;

  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: C.bg }}>
      <SafeAreaProvider>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <PhoneVerificationProvider>
              <LiveEvents />
              <StatusBar style="light" />
              <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: C.bg }, animation: "slide_from_right" }}>
                <Stack.Screen name="(tabs)" />
                <Stack.Screen name="login" options={{ animation: "fade" }} />
                <Stack.Screen name="games/new" options={{ animation: "slide_from_bottom" }} />
              </Stack>
            </PhoneVerificationProvider>
          </AuthProvider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
