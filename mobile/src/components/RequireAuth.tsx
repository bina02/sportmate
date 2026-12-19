import { Redirect, usePathname } from "expo-router";
import type { ReactNode } from "react";
import { View } from "react-native";
import { useAuth } from "../hooks/useAuth";
import { Loading } from "../ui/kit";
import { C } from "../ui/theme";

/** Sends signed-out visitors to the login screen, then back here after they sign in. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const pathname = usePathname();
  if (isLoading)
    return (
      <View style={{ flex: 1, backgroundColor: C.bg, justifyContent: "center" }}>
        <Loading />
      </View>
    );
  if (!user) return <Redirect href={{ pathname: "/login", params: pathname === "/" ? {} : { from: pathname } }} />;
  return children;
}

/** Wrap a screen so only signed-in users see it. */
export function signedIn<P extends object>(Screen: (props: P) => ReactNode) {
  return function SignedInScreen(props: P) {
    return (
      <RequireAuth>
        <Screen {...props} />
      </RequireAuth>
    );
  };
}
