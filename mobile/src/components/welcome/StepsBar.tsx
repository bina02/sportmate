import { Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon } from "../../ui/Icon";
import { leave } from "../../ui/Screen";
import { C } from "../../ui/theme";

/** The two-step progress line at the top of the welcome screens, with a back button on step 2. */
export function StepsBar({ step }: { step: 1 | 2 }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[s.bar, { paddingTop: insets.top + 14 }]}>
      {step === 2 && (
        <Pressable style={s.round} onPress={() => leave("/welcome/sports")} accessibilityLabel="戻る">
          <Icon name="back" size={18} color={C.text2} />
        </Pressable>
      )}
      <View style={s.steps} accessibilityLabel={`${step} / 2`}>
        <View style={[s.step, s.on]} />
        <View style={[s.step, step === 2 && s.on]} />
      </View>
    </View>
  );
}

/** The bar of thin segments used by the multi-step forms. */
export function Steps({ total, current }: { total: number; current: number }) {
  return (
    <View style={[s.steps, { paddingHorizontal: 20, paddingTop: 4 }]} accessibilityLabel={`${current} / ${total}`}>
      {Array.from({ length: total }, (_, i) => (
        <View key={i} style={[s.step, i < current && s.on]} />
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  bar: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 20, backgroundColor: C.bg },
  round: { width: 42, height: 42, borderRadius: 14, backgroundColor: C.surfaceSoft, alignItems: "center", justifyContent: "center" },
  steps: { flex: 1, flexDirection: "row", gap: 6 },
  step: { height: 4, flex: 1, borderRadius: 2, backgroundColor: C.line },
  on: { backgroundColor: C.primary },
});
