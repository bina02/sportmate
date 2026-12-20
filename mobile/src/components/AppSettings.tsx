import { StyleSheet, View } from "react-native";
import { usePushNotifications } from "../hooks/usePush";
import { Alert, SectionTitle, Stack, Switch, T } from "../ui/kit";
import { C } from "../ui/theme";

const PUSH_NOTES: Record<string, string> = {
  on: "空き枠のお知らせや中止の連絡が、この端末に届きます。",
  off: "オンにすると、アプリを閉じていても空き枠や中止の連絡が届きます。",
  denied: "端末の設定で通知がオフになっています。設定アプリからSportMateの通知を許可してください。",
  unavailable: "アプリのプッシュ通知は準備中です。お知らせはアプリ内で確認できます。",
};

/** Push notifications, on the settings screen. */
export function AppSettings() {
  const push = usePushNotifications();
  return (
    <Stack>
      <SectionTitle>アプリの設定</SectionTitle>
      <View style={s.row}>
        <View style={{ flex: 1, gap: 2 }}>
          <T strong>プッシュ通知</T>
          {push.state && <T muted>{PUSH_NOTES[push.state]}</T>}
          {push.failed && <Alert>設定できませんでした。もう一度お試しください。</Alert>}
        </View>
        {(push.state === "on" || push.state === "off") && (
          <Switch value={push.state === "on"} disabled={push.busy} onChange={(on) => (on ? push.enable() : push.disable())} />
        )}
      </View>
    </Stack>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
});
