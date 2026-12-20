import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { Icon, type IconName } from "../../ui/Icon";
import { T } from "../../ui/kit";
import { C } from "../../ui/theme";
import type { ReactNode } from "react";

/** 情報 / チャット, shown to the players seated in a game. */
export function GameTabs({ gameId, active }: { gameId: number; active: "info" | "chat" }) {
  const tab = (key: "info" | "chat", label: string, path: string) => (
    <Pressable
      key={key}
      style={[s.tab, active === key && { borderBottomColor: C.primary }]}
      onPress={() => active !== key && router.replace(path as never)}
      accessibilityRole="tab"
      accessibilityState={{ selected: active === key }}
    >
      <Text style={[s.text, active === key && { color: C.text, fontWeight: "700" }]}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={s.tabs}>
      {tab("info", "情報", `/games/${gameId}`)}
      {tab("chat", "チャット", `/games/${gameId}/chat`)}
    </View>
  );
}

/** One fact about a game on its page: an icon, a line and an optional second line. */
export function InfoRow({ icon, title, sub, action, last }: { icon: IconName; title: string; sub?: string; action?: ReactNode; last?: boolean }) {
  return (
    <View style={[s.infoRow, last && { borderBottomWidth: 0 }]}>
      <View style={s.infoIcon}>
        <Icon name={icon} size={18} color={C.primaryStrong} />
      </View>
      <View style={{ flex: 1 }}>
        <T strong style={{ fontSize: 14 }}>
          {title}
        </T>
        {sub && (
          <T muted small>
            {sub}
          </T>
        )}
      </View>
      {action}
    </View>
  );
}

const s = StyleSheet.create({
  tabs: { flexDirection: "row", backgroundColor: C.bg, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  tab: { flex: 1, minHeight: 44, alignItems: "center", justifyContent: "center", borderBottomWidth: 2, borderBottomColor: "transparent", marginBottom: -1 },
  text: { fontSize: 14, color: C.muted },
  infoRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 11, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  infoIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: C.primarySoft, alignItems: "center", justifyContent: "center" },
});
