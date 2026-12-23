import { useQuery } from "@tanstack/react-query";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { getMyRestriction } from "../../api/reports";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { isMinorStudent } from "../../components/AttendanceCard";
import { SectionHead } from "../../components/home";
import { MyGamesSection } from "../../components/MyGamesSection";
import { BioSection } from "../../components/profile/BioSection";
import { signedIn } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { useUserProfile } from "../../hooks/useFriends";
import { useReferenceData } from "../../hooks/useReferenceData";
import { AGE_GROUP_LABELS, SKILL_LEVEL_LABELS } from "../../lib/labels";
import { go } from "../../lib/nav";
import { sportEmoji } from "../../lib/sportCover";
import { formatDayTime } from "../../lib/time";
import type { Restriction } from "../../types/api";
import { Icon, type IconName } from "../../ui/Icon";
import { Avatar, Btn2, Loading, Row, T, Tag, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { C } from "../../ui/theme";

function RoundButton({ icon, label, onPress }: { icon: IconName; label: string; onPress: () => void }) {
  return (
    <Pressable style={({ pressed }) => [s.roundBtn, pressed && { backgroundColor: C.elevated }]} accessibilityLabel={label} accessibilityRole="button" onPress={onPress}>
      <Icon name={icon} size={19} color={C.text2} />
    </Pressable>
  );
}

/** One line on what the player cannot do while held, suspended or banned. */
function RestrictedBanner({ restriction }: { restriction: Restriction }) {
  const text =
    restriction.kind === "HOLD"
      ? "確認中のため、参加とメッセージが制限されています"
      : restriction.ends_at
        ? `${formatDayTime(restriction.ends_at)}まで、参加とメッセージが停止されています`
        : "アカウントの利用が停止されています";
  return (
    <View style={s.restricted} accessibilityRole="alert">
      <Icon name="shield" size={20} color={C.warn} />
      <Text style={s.restrictedText}>{text}</Text>
    </View>
  );
}

/** マイページ: the signed-in player's profile as others see it, their record and their games. */
export default signedIn(function ProfileScreen() {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const record = useUserProfile(user!.id).profile.data;
  const insets = useSafeAreaInsets();
  const restriction = useQuery({ queryKey: ["restriction"], queryFn: getMyRestriction }).data;
  if (!user) return null;
  const sportName = (code: string) => sports.find((sp) => sp.code === code)?.name ?? code;
  const a = record?.attendance;
  const rate = a?.attendance_rate ?? null;
  // Every game with a result: attended, no-show or cancelled close to the start.
  const counted = a ? a.attended + a.no_show + a.late_cancel + a.left_early : 0;

  return (
    <Screen
      title=""
      bare
      bottomInset={false}
      below={
        <View style={[s.bar, { paddingTop: insets.top + 10 }]}>
          <RoundButton icon="users" label="友達" onPress={() => go("/friends")} />
          <RoundButton icon="gear" label="設定" onPress={() => go("/settings")} />
        </View>
      }
      bodyStyle={{ gap: 16 }}
    >
      {restriction?.restricted && <RestrictedBanner restriction={restriction} />}
      <View style={s.top}>
        <Avatar person={user} size="xl" ring />
        <Row gap={6} style={{ marginTop: 4 }}>
          <Text style={s.name}>{user.nickname}</Text>
          {isMinorStudent(user.age_group) && <Tag tone="gray">{AGE_GROUP_LABELS[user.age_group]}</Tag>}
        </Row>
        <T muted>@{user.handle}</T>
        <T muted>📍 {user.home_area ?? "エリア未設定"}</T>
        <Btn2 small title="プロフィールを編集" onPress={() => go("/profile/edit")} style={{ marginTop: 4 }} />
      </View>

      {a ? (
        <>
          <View style={s.statRow}>
            <View style={s.stat}>
              <Text style={s.statValue}>
                {a.attended}
                {counted > 0 && <Text style={s.statOf}>/{counted}試合</Text>}
              </Text>
              <Text style={s.statLabel}>出席</Text>
            </View>
            <View style={[s.stat, s.statDivider]}>
              <Text style={[s.statValue, rate !== null && rate >= 0.9 && { color: C.success }, rate !== null && rate < 0.8 && { color: C.warn }]}>
                {rate === null ? "—" : `${Math.round(rate * 100)}%`}
              </Text>
              <Text style={s.statLabel}>出席率</Text>
            </View>
          </View>
          <Text style={[s.note, (rate === null || rate >= 0.9) && s.noteGood]}>
            {rate === null
              ? "まだ記録がありません。はじめての人は「—」と表示され、不利になりません。"
              : `出席率は、結果が出た${counted}試合(無断欠席・直前キャンセルを含む)のうち出席した割合です。ほかの人にも表示され、承認制の試合ではホストがこの記録を見て承認を決めます。`}
          </Text>
        </>
      ) : (
        <Loading />
      )}

      <BioSection bio={user.bio} editable />

      <SectionHead title="種目とレベル" link="編集" onLink={() => go("/profile/edit")} />
      {user.sports.length > 0 ? (
        <Row wrap>
          {user.sports.map((sp) => (
            <View key={sp.sport} style={s.levelChip}>
              <Text style={s.levelText}>
                {sportEmoji(sp.sport)} {sportName(sp.sport)}
                <Text style={{ color: C.primaryStrong }}>{"  "}{SKILL_LEVEL_LABELS[sp.skill_level]}</Text>
              </Text>
            </View>
          ))}
        </Row>
      ) : (
        <TextBtn title="種目を登録する" style={{ alignSelf: "flex-start" }} onPress={() => go("/profile/edit")} />
      )}

      <MyGamesSection />
    </Screen>
  );
});

const s = StyleSheet.create({
  restricted: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 14,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: C.warnLine,
    backgroundColor: C.warnSoft,
  },
  restrictedText: { color: C.warn, fontWeight: "700", fontSize: 14, flexShrink: 1 },
  bar: { flexDirection: "row", justifyContent: "flex-end", gap: 8, paddingHorizontal: 20 },
  roundBtn: { width: 42, height: 42, borderRadius: 14, backgroundColor: C.surfaceSoft, alignItems: "center", justifyContent: "center" },
  top: { alignItems: "center", gap: 6 },
  name: { color: C.text, fontSize: 22, fontWeight: "900" },
  statRow: { flexDirection: "row", backgroundColor: C.surface, borderWidth: 1, borderColor: C.lineSoft, borderRadius: 18 },
  stat: { flex: 1, alignItems: "center", paddingVertical: 14, gap: 2 },
  statDivider: { borderLeftWidth: 1, borderLeftColor: C.lineSoft },
  statValue: { color: C.text, fontSize: 19, fontWeight: "900" },
  statOf: { fontSize: 12, color: C.muted, fontWeight: "700" },
  statLabel: { fontSize: 10, color: C.muted },
  note: { fontSize: 12, lineHeight: 19, color: C.muted, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: C.surfaceSoft, overflow: "hidden" },
  noteGood: { backgroundColor: C.successSoft, color: "#9fd9c3" },
  levelChip: { paddingVertical: 8, paddingHorizontal: 12, borderRadius: 12, backgroundColor: C.surfaceSoft, borderWidth: 1, borderColor: C.line },
  levelText: { color: C.text, fontSize: 12, fontWeight: "700" },
});
