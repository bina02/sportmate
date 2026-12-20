import { Pressable, StyleSheet, Text, View } from "react-native";
import { signedIn } from "../components/RequireAuth";
import { useNotifications } from "../hooks/useNotifications";
import { go } from "../lib/nav";
import { describeNotification } from "../lib/notificationText";
import { formatTime } from "../lib/time";
import { Empty, Loading, TextBtn } from "../ui/kit";
import { Screen } from "../ui/Screen";
import { C } from "../ui/theme";

export default signedIn(function NotificationsScreen() {
  const n = useNotifications();
  const items = n.list.data ?? [];
  const anyUnread = items.some((item) => !item.read_at);

  return (
    <Screen title="お知らせ" back actions={anyUnread && <TextBtn title="すべて既読" onPress={n.markAllRead} />}>
      {n.list.isPending && <Loading />}
      {n.list.data?.length === 0 && <Empty>お知らせはまだありません。</Empty>}
      <View>
        {items.map((item) => {
          const { text, to } = describeNotification(item);
          return (
            <Pressable
              key={item.id}
              style={({ pressed }) => [s.row, pressed && { opacity: 0.7 }]}
              onPress={() => {
                if (!item.read_at) n.markRead(item.id);
                if (to) go(to);
              }}
            >
              <View style={[s.dot, item.read_at ? null : { backgroundColor: C.primary }]} />
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={[s.text, !item.read_at && { fontWeight: "600" }]}>{text}</Text>
                <Text style={s.time}>{formatTime(item.created_at)}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>
    </Screen>
  );
});

const s = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "flex-start", gap: 12, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  dot: { width: 8, height: 8, borderRadius: 4, marginTop: 7 },
  text: { color: C.text, fontSize: 14, lineHeight: 21 },
  time: { color: C.muted, fontSize: 12 },
});
