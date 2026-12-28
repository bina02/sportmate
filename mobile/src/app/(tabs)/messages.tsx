import { Link } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { LeaveChatSheet } from "../../components/chat/LeaveChat";
import { signedIn } from "../../components/RequireAuth";
import { useConversations } from "../../hooks/useChat";
import { go } from "../../lib/nav";
import { formatTime } from "../../lib/time";
import type { Conversation } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { SportCover } from "../../ui/SportCover";
import { Avatar, Btn2, Chip, Chips, Empty, IconButton, Loading, Row, Tag } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { C, PAD } from "../../ui/theme";

const KINDS = [
  { value: "GAME", label: "試合" },
  { value: "DM", label: "友達" },
] as const;

const EMPTY = {
  GAME: "参加が確定した試合ごとに、参加者だけのチャットができます。",
  DM: "友達のプロフィールからメッセージを送れます。",
};

export default signedIn(function MessagesScreen() {
  const conversations = useConversations();
  const [kind, setKind] = useState<Conversation["type"]>("GAME");
  const [leaving, setLeaving] = useState<Conversation>();
  const all = conversations.data ?? [];
  const shown = all.filter((c) => c.type === kind);
  const unread = (k: Conversation["type"]) => all.filter((c) => c.type === k && c.unread_count > 0).length;

  return (
    <Screen title={<Text style={s.bigTitle}>チャット</Text>} bottomInset={false}>
      <Chips>
        {KINDS.map((k) => (
          <Chip key={k.value} label={k.label} on={kind === k.value} onPress={() => setKind(k.value)} badge={unread(k.value) || undefined} />
        ))}
      </Chips>

      {conversations.isPending && <Loading />}
      {conversations.data && shown.length === 0 && (
        <View style={{ alignItems: "center", gap: 12 }}>
          <Empty>{EMPTY[kind]}</Empty>
          {kind === "DM" && <Btn2 small title="友達リストへ" onPress={() => go("/friends")} />}
        </View>
      )}

      <View style={{ marginHorizontal: -PAD }}>
        {shown.map((c) => (
          <View key={c.id} style={s.item}>
            <Link href={c.type === "GAME" ? `/games/${c.game_id}/chat` : `/messages/${c.id}`} asChild>
              <Pressable style={({ pressed }) => [s.row, pressed && { backgroundColor: C.surfaceSoft }]}>
                {c.other ? (
                  <Avatar person={c.other} size="chat" />
                ) : c.sport && c.game_id ? (
                  <SportCover sport={c.sport} seed={c.game_id} photo={c.cover_url} variant="chat" />
                ) : (
                  <View style={s.thumb}>
                    <Icon name="users" size={22} color={C.primaryStrong} />
                  </View>
                )}
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Row gap={6}>
                    <Text style={s.title} numberOfLines={1}>
                      {c.title}
                    </Text>
                    {(!c.can_send || c.can_leave) && <Tag tone="gray">{c.game_status === "CANCELLED" ? "中止" : "終了"}</Tag>}
                  </Row>
                  <Text style={[s.last, c.unread_count > 0 && s.lastUnread]} numberOfLines={1}>
                    {c.last_message ? c.last_message.body : "まだメッセージはありません"}
                  </Text>
                </View>
                <View style={s.side}>
                  {c.last_message && <Text style={s.time}>{formatTime(c.last_message.created_at)}</Text>}
                  {c.unread_count > 0 && (
                    <View style={s.unread}>
                      <Text style={s.unreadText}>{c.unread_count > 99 ? "99+" : c.unread_count}</Text>
                    </View>
                  )}
                </View>
              </Pressable>
            </Link>
            {c.can_leave && <IconButton name="exit" size={36} color={C.muted} label={`「${c.title}」のチャットから退出する`} onPress={() => setLeaving(c)} />}
          </View>
        ))}
      </View>
      {leaving && <LeaveChatSheet conversation={leaving} onClose={() => setLeaving(undefined)} />}
    </Screen>
  );
});

const s = StyleSheet.create({
  bigTitle: { color: C.text, fontSize: 24, fontWeight: "900" },
  item: { flexDirection: "row", alignItems: "center", paddingRight: 12 },
  row: { flex: 1, minWidth: 0, flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingLeft: PAD, paddingRight: 8 },
  thumb: { width: 54, height: 54, borderRadius: 16, backgroundColor: C.primarySoft, alignItems: "center", justifyContent: "center" },
  title: { color: C.text, fontSize: 15, fontWeight: "700", flexShrink: 1 },
  last: { fontSize: 13, color: C.muted, marginTop: 3 },
  lastUnread: { color: C.text, fontWeight: "600" },
  side: { alignItems: "flex-end", gap: 6 },
  time: { fontSize: 11, color: C.faint },
  unread: { minWidth: 20, height: 20, paddingHorizontal: 6, borderRadius: 10, backgroundColor: C.primary, alignItems: "center", justifyContent: "center" },
  unreadText: { color: "#fff", fontSize: 11, fontWeight: "900" },
});
