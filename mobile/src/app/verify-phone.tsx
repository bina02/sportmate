import { Redirect, router, useLocalSearchParams, type Href } from "expo-router";
import { View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { signedIn } from "../components/RequireAuth";
import { useAuth } from "../hooks/useAuth";
import { PhoneVerificationForm } from "../phone/PhoneVerification";
import { Screen } from "../ui/Screen";

/** The phone screen right after sign-in. */
export default signedIn(function PhoneVerifyScreen() {
  const { user } = useAuth();
  const insets = useSafeAreaInsets();
  const { returnTo } = useLocalSearchParams<{ returnTo?: string }>();
  const back = (returnTo || "/") as Href;

  // Already checked (or opened from an old link): nothing to do here.
  if (user && !user.phone_verification_required) return <Redirect href={back} />;

  return (
    <Screen bare title="" below={<View style={{ height: insets.top + 14 }} />} bodyStyle={{ flexGrow: 1, justifyContent: "center", paddingBottom: 120 }}>
      <PhoneVerificationForm
        onVerified={() => router.replace(back)}
        // The account switched to is an older one, already set up: go home.
        onSwitched={() => router.replace("/")}
      />
    </Screen>
  );
});
