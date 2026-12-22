import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";
import type { Progress } from "../../lib/gameProgress";
import { Icon } from "../../ui/Icon";
import { Card, Row, T } from "../../ui/kit";
import { C } from "../../ui/theme";

const TONE = {
  warn: { fg: C.warn, bg: C.warnSoft, line: C.warnLine },
  ok: { fg: C.success, bg: C.successSoft, line: C.successSoft },
  info: { fg: C.primaryStrong, bg: C.primarySoft, line: C.primarySoft },
} as const;

/** 試合までの流れ: four steps to kickoff, the one up now highlighted, and what it waits for. */
export function GameProgress({ progress, children }: { progress: Progress; children?: ReactNode }) {
  const { steps, current, tone, title, sub } = progress;
  const t = TONE[tone];
  // The line runs up to the first step not done yet (a seat can be done while 募集 is not).
  const lead = steps.findIndex((x) => x.state !== "done");
  const filled = Math.min(lead === -1 ? steps.length : lead, 3) / 3;
  return (
    <Card gap={12}>
      <Row between>
        <T strong>試合までの流れ</T>
        <T style={{ fontSize: 12, fontWeight: "800", color: t.fg }}>STEP {current} / 4</T>
      </Row>
      <View style={s.steps}>
        <View style={s.track}>
          <View style={[s.fill, { width: `${filled * 100}%` }]} />
        </View>
        {steps.map((x) => (
          <View key={x.label} style={s.step}>
            <View
              style={[
                s.dot,
                x.state === "done" && { backgroundColor: C.primary, borderColor: C.primary },
                x.state === "now" && { borderWidth: 3, borderColor: t.fg },
              ]}
            >
              {x.state === "done" && <Icon name="check" size={12} color="#fff" strokeWidth={3} />}
            </View>
            <T style={{ fontSize: 11, fontWeight: "800", color: x.state === "now" ? t.fg : x.state === "done" ? C.text2 : C.faint }}>{x.label}</T>
          </View>
        ))}
      </View>
      <View style={[s.note, { backgroundColor: t.bg, borderColor: t.line }]}>
        <T strong style={{ color: t.fg }}>
          {title}
        </T>
        <T muted small>
          {sub}
        </T>
      </View>
      {children}
    </Card>
  );
}

const s = StyleSheet.create({
  steps: { flexDirection: "row", justifyContent: "space-between", marginHorizontal: -6 },
  track: { position: "absolute", left: 32, right: 32, top: 10, height: 2, backgroundColor: C.line },
  fill: { height: 2, backgroundColor: C.primary },
  step: { width: 64, alignItems: "center", gap: 6 },
  dot: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: C.line, backgroundColor: C.bg, alignItems: "center", justifyContent: "center" },
  note: { padding: 10, borderRadius: 12, borderWidth: 1, gap: 2 },
});
