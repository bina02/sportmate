import { useState, type ReactNode } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { C } from "./theme";

/** A panel that slides up from the bottom over the screen. A tap outside or the back button closes it. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1 }}>
        <View style={s.backdrop}>
          <Pressable style={StyleSheet.absoluteFill} onPress={onClose} accessibilityLabel="閉じる" />
          <View style={[s.sheet, { paddingBottom: 24 + insets.bottom }]} accessibilityViewIsModal>
            <View style={s.handle} />
            <ScrollView contentContainerStyle={{ gap: 14 }} keyboardShouldPersistTaps="handled" bounces={false}>
              <Text style={s.title} accessibilityRole="header">
                {title}
              </Text>
              {children}
            </ScrollView>
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** Something that opens a sheet: `trigger` gets `open`, the content gets `close`. */
export function SheetTrigger({
  title,
  trigger,
  children,
}: {
  title: string;
  trigger: (open: () => void) => ReactNode;
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      {trigger(() => setOpen(true))}
      {open && (
        <Sheet title={title} onClose={close}>
          {children(close)}
        </Sheet>
      )}
    </>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(5,7,10,0.7)", justifyContent: "flex-end" },
  sheet: {
    maxHeight: "90%",
    backgroundColor: C.elevated,
    borderTopWidth: 1,
    borderColor: C.input,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    paddingTop: 12,
    paddingHorizontal: 20,
    gap: 14,
  },
  handle: { width: 40, height: 4, borderRadius: 2, backgroundColor: C.input, alignSelf: "center" },
  title: { fontSize: 18, fontWeight: "700", color: C.text },
});
