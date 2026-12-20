import { router, type Href } from "expo-router";
import { LinearGradient } from "expo-linear-gradient";
import type { ReactNode } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View, type ScrollViewInstance, type StyleProp, type ViewStyle } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { IconButton } from "./kit";
import { C, PAD } from "./theme";

type Props = {
  title: ReactNode;
  /** Shows a back button. A path goes there when there is no screen to go back to. */
  back?: Href | true;
  /** Buttons at the right end of the top bar. */
  actions?: ReactNode;
  /** The screen's main action, kept visible at the bottom. */
  footer?: ReactNode;
  /** Something between the top bar and the body, such as tabs. */
  below?: ReactNode;
  /** No top bar: the screen draws its own header in `below`, minding the top inset. */
  bare?: boolean;
  /** Pad the bottom for the home indicator (screens without the tab bar). */
  bottomInset?: boolean;
  bodyStyle?: StyleProp<ViewStyle>;
  /** false: the children lay themselves out (chat), without the scrolling body. */
  scroll?: boolean;
  scrollRef?: React.Ref<ScrollViewInstance>;
  refreshControl?: React.ComponentProps<typeof ScrollView>["refreshControl"];
  children: ReactNode;
};

/** Leave this screen: back if there is a screen to go back to, else to `fallback`. */
export function leave(fallback: Href = "/") {
  if (router.canGoBack()) router.back();
  else router.replace(fallback);
}

/** One screen: a top bar, the scrolling body and an optional fixed action at the bottom. */
export function Screen({ title, back, actions, footer, below, bare, bottomInset = true, bodyStyle, scroll = true, scrollRef, refreshControl, children }: Props) {
  const insets = useSafeAreaInsets();
  const bottom = bottomInset ? insets.bottom : 0;
  return (
    <KeyboardAvoidingView style={s.screen} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      {bare ? null : (
        <View style={[s.topbar, { paddingTop: insets.top, height: 56 + insets.top }, back ? { paddingLeft: 4 } : null]}>
          {back && <IconButton name="back" label="戻る" onPress={() => leave(back === true ? "/" : back)} />}
          {typeof title === "string" ? (
            <Text style={s.title} numberOfLines={1} accessibilityRole="header">
              {title}
            </Text>
          ) : (
            <View style={{ flex: 1, minWidth: 0 }}>{title}</View>
          )}
          {actions && <View style={s.actions}>{actions}</View>}
        </View>
      )}
      {below}
      {scroll ? (
        <ScrollView
          ref={scrollRef}
          style={{ flex: 1 }}
          contentContainerStyle={[s.body, !footer && { paddingBottom: 24 + bottom }, bodyStyle]}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          refreshControl={refreshControl}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={[{ flex: 1 }, bodyStyle]}>{children}</View>
      )}
      {footer && (
        <View style={[s.footer, { paddingBottom: 12 + bottom }]}>
          <LinearGradient colors={["rgba(11,13,17,0)", C.bg]} locations={[0, 0.25]} style={[StyleSheet.absoluteFill, { top: -16 }]} pointerEvents="none" />
          {footer}
        </View>
      )}
    </KeyboardAvoidingView>
  );
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  topbar: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingLeft: PAD,
    paddingRight: 12,
    backgroundColor: C.bg,
    borderBottomWidth: 1,
    borderBottomColor: C.lineSoft,
  },
  title: { flex: 1, fontSize: 17, fontWeight: "700", color: C.text },
  actions: { flexDirection: "row", alignItems: "center", gap: 4, marginLeft: "auto" },
  body: { gap: 12, paddingTop: 16, paddingHorizontal: PAD },
  footer: { paddingTop: 12, paddingHorizontal: PAD, gap: 8, backgroundColor: C.bg },
});
