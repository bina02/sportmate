import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { router, useLocalSearchParams, type Href } from "expo-router";
import { useEffect, useState } from "react";
import { AccessibilityInfo, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { errorMessage } from "../api/errors";
import { SocialButtons, useOAuthProviders } from "../components/SocialButtons";
import { useAuth } from "../hooks/useAuth";
import { Alert, Button, Field, Input } from "../ui/kit";
import { AppLogo } from "../ui/marks";

// One photo per sport, shown in this order. Credits: assets/login/CREDITS.md
const SLIDES = [
  require("../../assets/login/soccer.webp"),
  require("../../assets/login/surfing.webp"),
  require("../../assets/login/tennis.webp"),
  require("../../assets/login/basketball.webp"),
  require("../../assets/login/volleyball.webp"),
  require("../../assets/login/baseball.webp"),
  require("../../assets/login/badminton.webp"),
  require("../../assets/login/running.webp"),
  require("../../assets/login/golf.webp"),
];
const SLIDE_MS = 4500;

export default function LoginScreen() {
  const { accountDeleted, user } = useAuth();
  const { from } = useLocalSearchParams<{ from?: string }>();
  const returnTo = from || "/";
  const insets = useSafeAreaInsets();
  const { data: providers, isSuccess: providersLoaded } = useOAuthProviders();
  // LINE and Google are the only way in. A server that answers with no providers (local
  // development without keys) falls back to the email form so the app can still be tried.
  const noProviders = providersLoaded && providers.length === 0;
  const slide = useSlideshow() % SLIDES.length;

  // Signed in (here, or already): go on to where the user was headed.
  useEffect(() => {
    if (user) router.replace(returnTo as Href);
  }, [user, returnTo]);

  return (
    <KeyboardAvoidingView style={s.screen} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Image source={SLIDES[slide]} style={StyleSheet.absoluteFill} contentFit="cover" transition={900} />
      <LinearGradient
        colors={["rgba(0,0,0,.45)", "rgba(0,0,0,0)", "rgba(0,0,0,.1)", "rgba(0,0,0,.8)", "rgba(0,0,0,.95)"]}
        locations={[0, 0.22, 0.42, 0.66, 1]}
        style={StyleSheet.absoluteFill}
      />
      <ScrollView
        contentContainerStyle={[s.bottom, { paddingBottom: insets.bottom + 44 }]}
        keyboardShouldPersistTaps="handled"
        // Fixed like the web's login screen; only the email form (no providers) may need to scroll.
        scrollEnabled={noProviders}
        bounces={false}
        overScrollMode="never"
        showsVerticalScrollIndicator={false}
      >
        <View style={s.logo}>
          <AppLogo size={42} />
          <Text style={s.logoText}>SportMate</Text>
        </View>
        <Text style={s.tagline}>{"一緒に\nスポーツしよう。"}</Text>
        <Text style={s.sub}>近くの試合を見つけて、すぐ参加。</Text>
        {accountDeleted && <Alert tone="success">退会しました。ご利用ありがとうございました。</Alert>}
        <SocialButtons returnTo={returnTo} compact />
        {noProviders && <EmailLogin />}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

/** How many times the photo has changed; stays put when the system asks for reduced motion. */
function useSlideshow() {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;
    AccessibilityInfo.isReduceMotionEnabled().then((reduced) => {
      if (!reduced) timer = setInterval(() => setShown((n) => n + 1), SLIDE_MS);
    });
    return () => clearInterval(timer);
  }, []);
  return shown;
}

function EmailLogin() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await login(email, password);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <View style={{ gap: 8 }}>
      <Field label="メールアドレス">
        <Input value={email} onChangeText={setEmail} autoComplete="email" keyboardType="email-address" autoCapitalize="none" textContentType="emailAddress" />
      </Field>
      <Field label="パスワード">
        <Input value={password} onChangeText={setPassword} autoComplete="current-password" secureTextEntry textContentType="password" onSubmitEditing={submit} />
      </Field>
      {error && <Alert>{error}</Alert>}
      <Button title={submitting ? "ログイン中…" : "ログイン"} disabled={submitting || !email || !password} onPress={submit} />
    </View>
  );
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#000" },
  bottom: { flexGrow: 1, justifyContent: "flex-end", paddingHorizontal: 24, gap: 10 },
  logo: { flexDirection: "row", alignItems: "center", gap: 10 },
  logoText: { fontSize: 26, fontWeight: "900", color: "#fff" },
  tagline: { fontSize: 30, fontWeight: "900", lineHeight: 39, marginTop: 6, color: "#fff" },
  sub: { fontSize: 14, color: "rgba(255,255,255,0.75)", marginBottom: 12 },
});
