import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";
import { Icon, type IconName } from "../../ui/Icon";
import { T } from "../../ui/kit";
import { C } from "../../ui/theme";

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
  infoRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 11, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  infoIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: C.primarySoft, alignItems: "center", justifyContent: "center" },
});
