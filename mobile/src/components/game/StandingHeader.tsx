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

/** One colour per state: the card, its label and its steps share it. */
export const STANDING_COLORS: Record<StandingKind, { fg: string; bg: string; line: string }> = {
  answer: { fg: C.action, bg: C.actionSoft, line: `${C.action}73` },
  offer: { fg: C.action, bg: C.actionSoft, line: `${C.action}73` },
  joined: { fg: C.success, bg: C.successSoft, line: `${C.success}73` },
  pending: { fg: C.warn, bg: C.warnSoft, line: `${C.warn}73` },
  waitlisted: { fg: C.wait, bg: C.waitSoft, line: `${C.wait}73` },
};

/** The top of the viewer's own card: their state in big coloured letters, and the steps to a seat. */
export function StandingHeader({ standing }: { standing: Standing }) {
  const { fg, line } = STANDING_COLORS[standing.kind];
  return (
    <View style={{ gap: 12, marginBottom: 4 }}>
      <Row gap={12}>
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
      {standing.steps.length > 0 && (
        <View style={s.steps}>
          <View style={s.track}>
            <View style={{ width: "50%", height: 2, backgroundColor: fg }} />
          </View>
          {standing.steps.map((x) => (
            <View key={x.label} style={s.step}>
              <View
                style={[
                  s.dot,
                  x.state === "done" && { backgroundColor: fg, borderColor: fg },
                  x.state === "now" && { borderWidth: 3, borderColor: fg },
                ]}
              >
                {x.state === "done" && <Icon name="check" size={11} color={C.bg} strokeWidth={3} />}
              </View>
              <T style={{ fontSize: 11, fontWeight: "800", color: x.state === "now" ? fg : x.state === "done" ? C.text2 : C.faint }}>{x.label}</T>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  icon: { width: 42, height: 42, borderRadius: 13, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  steps: { flexDirection: "row", justifyContent: "space-between" },
  track: { position: "absolute", left: 42, right: 42, top: 9, height: 2, backgroundColor: C.line },
  step: { width: 84, alignItems: "center", gap: 5 },
  dot: { width: 20, height: 20, borderRadius: 10, borderWidth: 2, borderColor: C.line, backgroundColor: C.bg, alignItems: "center", justifyContent: "center" },
});
