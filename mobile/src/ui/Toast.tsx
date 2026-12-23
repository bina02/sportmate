import { useCallback, useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon } from "./Icon";
import { C, R } from "./theme";

/** A short message at the bottom of the screen that goes away by itself. */
export function useToast(duration = 2500) {
  const [text, setText] = useState<string | null>(null);
  const insets = useSafeAreaInsets();
  useEffect(() => {
    if (text === null) return;
    const timer = setTimeout(() => setText(null), duration);
    return () => clearTimeout(timer);
  }, [text, duration]);
  const show = useCallback((message: string) => setText(message), []);
  const toast =
    text === null ? null : (
      <View style={[s.toast, { bottom: 24 + insets.bottom }]} accessibilityLiveRegion="polite" pointerEvents="none">
        <Icon name="check" size={20} color={C.success} />
        <Text style={s.text}>{text}</Text>
      </View>
    );
  return { toast, show };
}

const s = StyleSheet.create({
  toast: {
    position: "absolute",
    left: 20,
    right: 20,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderRadius: R.control,
    backgroundColor: C.text,
  },
  text: { color: C.bg, fontWeight: "700", fontSize: 15, flexShrink: 1 },
});
