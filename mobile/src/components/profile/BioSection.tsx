import { Pressable, StyleSheet, Text, View } from "react-native";
import { go } from "../../lib/nav";
import { Card, T } from "../../ui/kit";
import { C, R } from "../../ui/theme";
import { SectionHead } from "../home";

/**
 * 自己紹介: the player's bio in its own card, shown the same way on マイページ and on
 * other players' profiles. On your own page an empty bio becomes a prompt to write one.
 */
export function BioSection({ bio, editable = false }: { bio: string | null; editable?: boolean }) {
  const text = bio?.trim();
  return (
    <View style={{ gap: 10 }}>
      <SectionHead title="自己紹介" link={editable && text ? "編集" : undefined} onLink={() => go("/profile/edit")} />
      {text ? (
        <Card style={s.card}>
          <Text style={s.text} selectable>
            {text}
          </Text>
        </Card>
      ) : editable ? (
        <Pressable style={({ pressed }) => [s.empty, pressed && { borderColor: C.input }]} onPress={() => go("/profile/edit")}>
          <T strong>自己紹介を書いてみよう</T>
          <T muted style={{ lineHeight: 21 }}>
            好きな種目やプレースタイル、参加しやすい曜日などを書くと、一緒にプレーする人が安心できます。
          </T>
          <T style={{ color: C.primaryStrong, fontSize: 13, fontWeight: "600", marginTop: 2 }}>＋ 自己紹介を書く</T>
        </Pressable>
      ) : (
        <Card style={s.card}>
          <T muted>まだ自己紹介はありません。</T>
        </Card>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { paddingVertical: 16, paddingHorizontal: 18 },
  text: { color: C.text, fontSize: 15, lineHeight: 26 },
  empty: { gap: 6, paddingVertical: 16, paddingHorizontal: 18, borderWidth: 1.5, borderStyle: "dashed", borderColor: C.line, borderRadius: R.card },
});
