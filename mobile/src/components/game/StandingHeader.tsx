import { StyleSheet, View } from "react-native";
import type { Standing, StandingKind } from "../../lib/myStanding";
import { Icon, type IconName } from "../../ui/Icon";
import { Row, T } from "../../ui/kit";
import { C } from "../../ui/theme";

const ICONS: Record<StandingKind, IconName> = {
  answer: "bell",
  offer: "bell",
  joined: "check",
  pending: "hourglass",
  waitlisted: "queue",
};

/** One colour per state: the card and its label share it. */
export const STANDING_COLORS: Record<StandingKind, { fg: string; bg: string; line: string }> = {
  answer: { fg: C.action, bg: C.actionSoft, line: `${C.action}73` },
  offer: { fg: C.action, bg: C.actionSoft, line: `${C.action}73` },
  joined: { fg: C.success, bg: C.successSoft, line: `${C.success}73` },
  pending: { fg: C.warn, bg: C.warnSoft, line: `${C.warn}73` },
  waitlisted: { fg: C.wait, bg: C.waitSoft, line: `${C.wait}73` },
};

/** The top of the viewer's own card: their state in big coloured letters. */
export function StandingHeader({ standing }: { standing: Standing }) {
  const { fg, line } = STANDING_COLORS[standing.kind];
  return (
    <Row gap={12} style={{ marginBottom: 4 }}>
      <View style={[s.icon, { backgroundColor: `${fg}24`, borderColor: line }]}>
        <Icon name={ICONS[standing.kind]} size={20} color={fg} />
      </View>
      <View style={{ flex: 1 }}>
        <T muted small>
          あなたの参加状況
        </T>
        <T style={{ fontSize: 19, lineHeight: 26, fontWeight: "900", color: fg }}>{standing.label}</T>
      </View>
    </Row>
  );
}

const s = StyleSheet.create({
  icon: { width: 42, height: 42, borderRadius: 13, borderWidth: 1, alignItems: "center", justifyContent: "center" },
});
