import { LinearGradient } from "expo-linear-gradient";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { go } from "../../lib/nav";
import { finishPractice, practiceAutoStart, practiceAutoStarted, practiceGame } from "../../lib/tutorial";
import { Icon } from "../../ui/Icon";
import { Button, T, Tag, TextBtn } from "../../ui/kit";
import { AppLogo } from "../../ui/marks";
import { Sheet } from "../../ui/Sheet";
import { C } from "../../ui/theme";

const STEPS = ["試合を作ってみる", "コーチの試合に参加する", "チャットであいさつ"];

export function StepNo({ n, done, color = "rgba(255,255,255,0.18)" }: { n: number; done?: boolean; color?: string }) {
  return (
    <View style={[s.stepNo, { backgroundColor: done ? C.success : color }]}>
      {done ? <Icon name="check" size={12} color="#fff" strokeWidth={3} /> : <Text style={s.stepNoText}>{n}</Text>}
    </View>
  );
}

export function CoachNote({ children }: { children: string }) {
  return (
    <View style={s.coachNote}>
      <AppLogo size={28} />
      <T style={{ fontSize: 13, lineHeight: 21, flex: 1 }}>{children}</T>
    </View>
  );
}

/**
 * The practice at the top of home for a new player: post a game, then join the coach's
 * game and say hello in its chat. A line under the card says nobody sees it and skips it.
 * Right after signing up, its explanation opens by itself the first time home shows.
 */
export function PracticeSpot({ onSkip }: { onSkip: () => void }) {
  const [explaining, setExplaining] = useState(practiceAutoStart);
  // Step 1 done: carry on from joining.
  const created = practiceGame() !== null;
  const start = () => {
    setExplaining(false);
    go(created ? "/practice/join" : "/practice/create");
  };

  // Only the first visit to home opens it; closing it leaves the card to tap later.
  useEffect(() => {
    practiceAutoStarted();
  }, []);

  return (
    <View style={{ gap: 12 }}>
      <View style={s.card}>
        <LinearGradient colors={["#2f6bff", "#1a3fc0", "#0f2270"]} start={{ x: 0.8, y: 0.2 }} end={{ x: 0.1, y: 1 }} style={StyleSheet.absoluteFill} />
        <Text style={s.kicker}>PRACTICE</Text>
        <Text style={s.target}>🎯</Text>
        <View style={s.text}>
          <Tag tone="practice">チュートリアル</Tag>
          <Text style={s.title}>作って、参加してみよう</Text>
          <View style={{ gap: 4, marginTop: 2 }}>
            {STEPS.map((step, i) => {
              const done = i === 0 && created;
              return (
                <View key={step} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                  <StepNo n={i + 1} done={done} />
                  <Text style={[s.step, done && { color: "#9fb0d8", textDecorationLine: "line-through" }]}>{step}</Text>
                </View>
              );
            })}
          </View>
          <View style={s.foot}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <AppLogo size={20} />
              <Text style={{ fontSize: 12, fontWeight: "700", color: "#d6dbe6" }}>コーチ:SportMate</Text>
            </View>
            <Pressable style={s.join} onPress={start}>
              <Text style={{ color: "#0b0d11", fontWeight: "900", fontSize: 15 }}>{created ? "つづける" : "はじめる"}</Text>
            </Pressable>
          </View>
        </View>
      </View>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 4 }}>
        <T muted small style={{ flex: 1, lineHeight: 18 }}>
          {created ? "次はコーチの試合に参加しよう。" : "本番と同じ画面で練習できます。"}誰にも公開・通知されません。
        </T>
        <TextBtn
          small
          muted
          title="スキップ"
          onPress={() => {
            finishPractice();
            onSkip();
          }}
        />
      </View>

      {explaining && (
        <Sheet title="はじめての練習" onClose={() => setExplaining(false)}>
          <Text style={{ fontSize: 12, fontWeight: "800", color: C.primaryStrong }}>3ステップ・約1分</Text>
          <View>
            {STEPS.map((step, i) => (
              <View key={step} style={s.planRow}>
                <StepNo n={i + 1} color={C.primary} />
                <T style={{ fontSize: 14, fontWeight: "700" }}>{step}</T>
              </View>
            ))}
          </View>
          <CoachNote>SportMateでは、試合を作る人(ホスト)と参加する人がいます。両方を練習用の試合で体験してみましょう。</CoachNote>
          <Button title="はじめる" onPress={start} />
        </Sheet>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { height: 300, borderRadius: 22, overflow: "hidden", borderWidth: 2, borderColor: "rgba(255,255,255,0.9)" },
  kicker: { position: "absolute", left: 18, top: 16, fontSize: 12, fontWeight: "800", letterSpacing: 2, color: "rgba(255,255,255,0.6)" },
  target: { position: "absolute", right: 14, top: 28, fontSize: 120, lineHeight: 138, transform: [{ rotate: "-8deg" }] },
  text: { position: "absolute", left: 18, right: 16, bottom: 16, gap: 6 },
  title: { fontSize: 20, fontWeight: "900", color: "#fff" },
  step: { fontSize: 13, fontWeight: "700", color: "#e4e8f2" },
  stepNo: { width: 20, height: 20, borderRadius: 10, alignItems: "center", justifyContent: "center" },
  stepNoText: { color: "#fff", fontSize: 11, fontWeight: "900" },
  foot: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 6 },
  join: { backgroundColor: "#fff", paddingVertical: 10, paddingHorizontal: 22, borderRadius: 12 },
  planRow: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 11, borderBottomWidth: 1, borderBottomColor: C.line },
  coachNote: { flexDirection: "row", gap: 10, alignItems: "flex-start", backgroundColor: C.primarySoft, borderRadius: 14, paddingVertical: 12, paddingHorizontal: 14 },
});
