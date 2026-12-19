import { router } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Animated, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type ScrollViewInstance } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useCoachGame } from "../../components/practice/PracticeGameView";
import { signedIn } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { finishPractice } from "../../lib/tutorial";
import { Icon } from "../../ui/Icon";
import { Button, Tag } from "../../ui/kit";
import { AppLogo } from "../../ui/marks";
import { Screen } from "../../ui/Screen";
import { C, PAD } from "../../ui/theme";

type Line = { from: "coach" | "me" | "system"; text: string };

const QUICK_REPLIES = ["よろしくお願いします!", "初心者です🔰", "何を持っていけば?"];
const TYPING_MS = 900;

/**
 * Step 3 of the practice, the chat of the coach's game the player just joined: a scripted
 * coach explains the game chat, the player says hello, and the practice ends.
 * Nothing here is sent to the server.
 */
export default signedIn(function PracticeChatScreen() {
  const { user } = useAuth();
  const game = useCoachGame();
  const name = user?.nickname ?? "あなた";
  const [lines, setLines] = useState<Line[]>([{ from: "system", text: `${name}さんが参加しました🎉` }]);
  const [typing, setTyping] = useState(false);
  const [greeted, setGreeted] = useState(false);
  const [cleared, setCleared] = useState(false);
  const [draft, setDraft] = useState("");
  const scroller = useRef<ScrollViewInstance>(null);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const insets = useSafeAreaInsets();

  // The coach "types" each message, one after the other.
  const coachSays = (texts: string[], then?: () => void) => {
    texts.forEach((text, i) => {
      timers.current.push(setTimeout(() => setTyping(true), i * (TYPING_MS + 400)));
      timers.current.push(
        setTimeout(
          () => {
            setTyping(false);
            setLines((l) => [...l, { from: "coach", text }]);
            if (i === texts.length - 1) then?.();
          },
          i * (TYPING_MS + 400) + TYPING_MS,
        ),
      );
    });
  };

  useEffect(() => {
    coachSays([
      `${name}さん、参加ありがとう!\n試合に参加すると、このチャットで主催者や仲間と話せます。`,
      "集合場所や持ち物の相談はここで。\n試しに一言あいさつしてみましょう👇",
    ]);
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
    // Runs once: the script starts when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const send = (text: string) => {
    const body = text.trim();
    if (!body || greeted) return;
    setDraft("");
    setGreeted(true);
    setLines((l) => [...l, { from: "me", text: body }]);
    coachSays(["ばっちりです👍\n試合を作る・参加する・チャット、これで全部体験できました。\n次は本番の試合を探しましょう!"], () => {
      timers.current.push(setTimeout(() => setCleared(true), 1400));
    });
  };

  if (cleared) {
    return (
      <PracticeClear
        onDone={() => {
          finishPractice();
          router.replace("/search");
        }}
      />
    );
  }

  const title = (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
      <AppLogo size={28} />
      <View style={{ flexShrink: 1 }}>
        <Text style={{ color: C.text, fontSize: 16, fontWeight: "700" }} numberOfLines={1}>
          {game.title}
        </Text>
        <Text style={{ color: C.muted, fontSize: 11 }}>参加者 {game.current_count + 1}人</Text>
      </View>
    </View>
  );

  return (
    <Screen title={title} back="/" actions={<Tag tone="practice">練習</Tag>} scroll={false}>
      <ScrollView
        ref={scroller}
        style={{ flex: 1 }}
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        onContentSizeChange={() => scroller.current?.scrollToEnd({ animated: true })}
      >
        {lines.map((line, i) =>
          line.from === "system" ? (
            <Text key={i} style={s.system}>
              {line.text}
            </Text>
          ) : (
            <View key={i} style={[s.bubbleRow, line.from === "me" && s.mineRow]}>
              {line.from === "coach" && (lines[i + 1]?.from !== "coach" ? <AppLogo size={28} /> : <View style={{ width: 28 }} />)}
              <View style={[s.bubble, line.from === "me" && s.mine]}>
                <Text style={s.bubbleText}>{line.text}</Text>
              </View>
            </View>
          ),
        )}
        {typing && (
          <View style={s.bubbleRow}>
            <AppLogo size={28} />
            <View style={[s.bubble, s.typing]} accessibilityLabel="入力中">
              <TypingDot delay={0} />
              <TypingDot delay={150} />
              <TypingDot delay={300} />
            </View>
          </View>
        )}
      </ScrollView>
      <View style={[s.footer, { paddingBottom: 10 + insets.bottom }]}>
        {!greeted && (
          <View style={s.quickReplies}>
            {QUICK_REPLIES.map((q) => (
              <Pressable key={q} style={({ pressed }) => [s.quickReply, pressed && { opacity: 0.7 }]} onPress={() => send(q)}>
                <Text style={s.quickReplyText}>{q}</Text>
              </Pressable>
            ))}
          </View>
        )}
        <View style={s.composer}>
          <TextInput
            style={s.input}
            accessibilityLabel="メッセージ"
            placeholder="メッセージを入力"
            placeholderTextColor={C.faint}
            maxLength={200}
            editable={!greeted}
            value={draft}
            onChangeText={setDraft}
            returnKeyType="send"
            onSubmitEditing={() => send(draft)}
          />
          <Pressable
            style={[s.sendBtn, (greeted || !draft.trim()) && { backgroundColor: C.primaryDisabled }]}
            accessibilityRole="button"
            accessibilityLabel="送信"
            disabled={greeted || !draft.trim()}
            onPress={() => send(draft)}
          >
            <Icon name="send" size={20} color={greeted || !draft.trim() ? C.muted : C.onPrimary} />
          </Pressable>
        </View>
      </View>
    </Screen>
  );
});

function TypingDot({ delay }: { delay: number }) {
  const [v] = useState(() => new Animated.Value(0));
  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.delay(delay),
        Animated.timing(v, { toValue: 1, duration: 250, useNativeDriver: true }),
        Animated.timing(v, { toValue: 0, duration: 250, useNativeDriver: true }),
        Animated.delay(500 - delay),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [v, delay]);
  return (
    <Animated.View
      style={[
        s.dot,
        { opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }), transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [0, -3] }) }] },
      ]}
    />
  );
}

const CONFETTI = ["#ff5fa2", "#2ab3ff", "#14c38e", "#f5b82e", "#ffffff", "#1d5bff"];

function Confetti({ i }: { i: number }) {
  const [fall] = useState(() => new Animated.Value(0));
  useEffect(() => {
    const loop = Animated.loop(Animated.timing(fall, { toValue: 1, duration: 2600, delay: (i % 7) * 180, useNativeDriver: true }));
    loop.start();
    return () => loop.stop();
  }, [fall, i]);
  return (
    <Animated.View
      style={{
        position: "absolute",
        top: -20,
        left: `${(i * 37) % 100}%`,
        width: 8,
        height: 14,
        borderRadius: 2,
        backgroundColor: CONFETTI[i % CONFETTI.length],
        transform: [
          { translateY: fall.interpolate({ inputRange: [0, 1], outputRange: [0, 900] }) },
          { rotate: fall.interpolate({ inputRange: [0, 1], outputRange: ["0deg", `${360 + i * 20}deg`] }) },
        ],
      }}
    />
  );
}

function PracticeClear({ onDone }: { onDone: () => void }) {
  const insets = useSafeAreaInsets();
  const [pop] = useState(() => new Animated.Value(0.4));
  useEffect(() => {
    Animated.spring(pop, { toValue: 1, friction: 4, useNativeDriver: true }).start();
  }, [pop]);
  return (
    <View style={[s.clear, { paddingTop: insets.top, paddingBottom: 12 + insets.bottom }]}>
      <View style={StyleSheet.absoluteFill} pointerEvents="none">
        {Array.from({ length: 28 }, (_, i) => (
          <Confetti key={i} i={i} />
        ))}
      </View>
      <View style={s.clearBody}>
        <Animated.View style={[s.medal, { transform: [{ scale: pop }], opacity: pop }]}>
          <Text style={{ fontSize: 84 }}>🎯</Text>
        </Animated.View>
        <Text style={s.kicker}>TUTORIAL CLEAR</Text>
        <Text style={s.clearTitle}>{"練習クリア!\n準備はばっちり"}</Text>
        <Text style={s.clearSub}>{"これでSportMateの使い方はばっちり。\n練習試合はホームから消えます。"}</Text>
        <View style={s.clearList}>
          {["試合を作る", "試合に参加する", "チャットであいさつ"].map((t) => (
            <View key={t} style={s.clearItem}>
              <View style={s.clearCheck}>
                <Icon name="check" size={14} color="#fff" strokeWidth={3} />
              </View>
              <Text style={{ color: C.text, fontSize: 14 }}>{t}</Text>
            </View>
          ))}
        </View>
      </View>
      <View style={{ paddingHorizontal: PAD }}>
        <Button title="本番の試合を探す" onPress={onDone} />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  body: { padding: PAD, gap: 8, flexGrow: 1, justifyContent: "flex-end" },
  system: { alignSelf: "center", fontSize: 12, color: C.muted, backgroundColor: C.surface, paddingVertical: 5, paddingHorizontal: 12, borderRadius: 12, overflow: "hidden", marginVertical: 4 },
  bubbleRow: { flexDirection: "row", alignItems: "flex-end", gap: 6, maxWidth: "85%" },
  mineRow: { alignSelf: "flex-end", flexDirection: "row-reverse" },
  bubble: { paddingVertical: 8, paddingHorizontal: 12, borderRadius: 18, borderBottomLeftRadius: 6, backgroundColor: C.elevated, flexShrink: 1 },
  mine: { backgroundColor: C.primary, borderBottomLeftRadius: 18, borderBottomRightRadius: 6 },
  bubbleText: { color: C.text, fontSize: 15, lineHeight: 22 },
  typing: { flexDirection: "row", gap: 4, paddingVertical: 13, paddingHorizontal: 14 },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: C.muted },
  footer: { paddingHorizontal: PAD, paddingTop: 10, gap: 10, borderTopWidth: 1, borderTopColor: C.lineSoft, backgroundColor: C.bg },
  quickReplies: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  quickReply: { borderWidth: 1.5, borderColor: C.primary, paddingVertical: 8, paddingHorizontal: 14, borderRadius: 18 },
  quickReplyText: { color: C.primaryStrong, fontWeight: "700", fontSize: 13 },
  composer: { flexDirection: "row", gap: 8, alignItems: "flex-end" },
  input: { flex: 1, height: 44, paddingHorizontal: 16, borderRadius: 22, backgroundColor: C.surfaceSoft, color: C.text, fontSize: 15 },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.primary, alignItems: "center", justifyContent: "center" },
  clear: { flex: 1, backgroundColor: "#13246a", overflow: "hidden" },
  clearBody: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10, paddingHorizontal: PAD },
  medal: {
    width: 150,
    height: 150,
    borderRadius: 75,
    backgroundColor: "#f5b82e",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 14,
    borderWidth: 14,
    borderColor: "rgba(255,255,255,0.06)",
  },
  kicker: { fontSize: 12, fontWeight: "800", letterSpacing: 1.7, color: "#f5b82e" },
  clearTitle: { fontSize: 28, fontWeight: "900", lineHeight: 38, color: "#fff", textAlign: "center" },
  clearSub: { fontSize: 13, lineHeight: 22, color: C.text2, textAlign: "center" },
  clearList: { marginTop: 14, paddingVertical: 6, paddingHorizontal: 16, alignSelf: "stretch", backgroundColor: "rgba(255,255,255,0.06)", borderRadius: 18 },
  clearItem: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 10 },
  clearCheck: { width: 22, height: 22, borderRadius: 11, backgroundColor: C.success, alignItems: "center", justifyContent: "center" },
});
