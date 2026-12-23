import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { errorMessage } from "../../api/errors";
import { replaceMySports } from "../../api/users";
import { ME_KEY } from "../../auth/AuthProvider";
import { signedIn } from "../../components/RequireAuth";
import { StepsBar } from "../../components/welcome/StepsBar";
import { useAuth } from "../../hooks/useAuth";
import { isProfileSport, useReferenceData } from "../../hooks/useReferenceData";
import { sportCover } from "../../lib/sportCover";
import type { MyProfile } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { Alert, Button, T, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { SPORT_PHOTOS } from "../../ui/sportPhotos";
import { C } from "../../ui/theme";

export default signedIn(function WelcomeSportsScreen() {
  const { user } = useAuth();
  return user ? <SportsForm user={user} /> : null;
});

/** First step after signing up: the sports the player is interested in, as photo cards. */
function SportsForm({ user }: { user: MyProfile }) {
  const { sports } = useReferenceData();
  const queryClient = useQueryClient();
  const [picked, setPicked] = useState(() => new Set(user.sports.map((s) => s.sport)));
  const playable = sports.filter((s) => isProfileSport(s.code));

  const save = useMutation({
    // Keep the level of a sport already on the profile; a new one starts as 初心者.
    mutationFn: () => {
      const levels = new Map(user.sports.map((s) => [s.sport, s.skill_level]));
      return replaceMySports([...picked].map((sport) => ({ sport, skill_level: levels.get(sport) ?? "BEGINNER" })));
    },
    onSuccess: (me) => {
      queryClient.setQueryData(ME_KEY, me);
      router.push("/welcome/profile");
    },
  });

  const toggle = (code: string) =>
    setPicked((now) => {
      const next = new Set(now);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });

  return (
    <Screen
      bare
      title=""
      below={<StepsBar step={1} />}
      bodyStyle={{ gap: 14, paddingTop: 22 }}
      footer={
        <>
          {save.isError && <Alert>{errorMessage(save.error)}</Alert>}
          <Button
            title={picked.size === 0 ? "1つ以上選んでください" : save.isPending ? "保存中…" : `次へ(${picked.size}つ選択中)`}
            disabled={picked.size === 0 || save.isPending}
            onPress={() => save.mutate()}
          />
          <TextBtn title="あとで選ぶ" muted style={{ alignSelf: "center" }} onPress={() => router.push("/welcome/profile")} />
        </>
      }
    >
      <T style={s.title}>{"興味のあるスポーツを\n選んでください"}</T>
      <T muted small>
        選んだスポーツの試合をホームでおすすめします。あとから変更できます。
      </T>
      <View style={s.grid}>
        {playable.map((sp) => {
          const cover = sportCover(sp.code, sp.name);
          const on = picked.has(sp.code);
          return (
            <Pressable
              key={sp.code}
              style={[s.card, on && { borderColor: C.primary }]}
              onPress={() => toggle(sp.code)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: on }}
              accessibilityLabel={sp.name}
            >
              {cover.photo && SPORT_PHOTOS[cover.photo] ? (
                <Image source={SPORT_PHOTOS[cover.photo]} style={StyleSheet.absoluteFill} contentFit="cover" />
              ) : (
                <LinearGradient colors={cover.gradient} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[StyleSheet.absoluteFill, s.emojiWrap]}>
                  <Text style={{ fontSize: 44 }}>{cover.emoji}</Text>
                </LinearGradient>
              )}
              <LinearGradient colors={["rgba(0,0,0,0)", "rgba(0,0,0,.72)"]} locations={[0.4, 1]} style={StyleSheet.absoluteFill} />
              {on && <View style={[StyleSheet.absoluteFill, { backgroundColor: "rgba(29,91,255,0.22)" }]} />}
              <Text style={s.name}>{sp.name}</Text>
              <View style={[s.check, on && { backgroundColor: C.primary, borderColor: C.primary }]}>{on && <Icon name="check" size={14} color="#fff" strokeWidth={3.2} />}</View>
            </Pressable>
          );
        })}
      </View>
    </Screen>
  );
}

const s = StyleSheet.create({
  title: { fontSize: 26, fontWeight: "900", lineHeight: 36 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 6 },
  card: { width: "48.5%", aspectRatio: 1.42, borderRadius: 16, overflow: "hidden", borderWidth: 2, borderColor: "transparent", backgroundColor: C.elevated },
  emojiWrap: { alignItems: "center", justifyContent: "center", paddingBottom: 18 },
  name: { position: "absolute", left: 11, right: 8, bottom: 9, fontSize: 14, lineHeight: 18, fontWeight: "800", color: "#fff", textShadowColor: "rgba(0,0,0,.5)", textShadowRadius: 4 },
  check: { position: "absolute", top: 9, right: 9, width: 24, height: 24, borderRadius: 12, borderWidth: 2, borderColor: "rgba(255,255,255,.85)", backgroundColor: "rgba(0,0,0,.2)", alignItems: "center", justifyContent: "center" },
});
