import { useLocalSearchParams } from "expo-router";
import { useEffect, useState, type ReactNode } from "react";
import { Pressable, View } from "react-native";
import { openDm } from "../api/chat";
import { MyQrCode } from "../components/profile/MyQrCode";
import { signedIn } from "../components/RequireAuth";
import { useAuth } from "../hooks/useAuth";
import { useFriends } from "../hooks/useFriends";
import { go } from "../lib/nav";
import type { Member } from "../types/api";
import { Alert, Avatar, Btn2, Card, Field, Input, List, ListRow, Row, SectionTitle, Stack, T, Tag } from "../ui/kit";
import { REPORTED } from "../components/report/ReportSheet";
import { Screen } from "../ui/Screen";
import { useToast } from "../ui/Toast";

export default signedIn(function FriendsScreen() {
  const f = useFriends();
  const { user: me } = useAuth();
  const [showQr, setShowQr] = useState(false);
  const friendIds = new Set(f.friends.data?.map((u) => u.id));
  const sentIds = new Set(f.requests.data?.outgoing.map((u) => u.id));
  const incoming = f.requests.data?.incoming ?? [];
  const outgoing = f.requests.data?.outgoing ?? [];
  const blocks = f.blocks.data ?? [];
  const message = async (id: number) => go(`/messages/${(await openDm(id)).id}`);
  // A report that also blocked someone comes back here.
  const { toast, show: showToast } = useToast();
  const reported = useLocalSearchParams<{ toast?: string }>().toast === "reported";
  useEffect(() => {
    if (reported) showToast(REPORTED);
  }, [reported, showToast]);

  return (
    <Screen title="友達" back="/profile">
      {toast}
      {f.error && <Alert>操作できませんでした。画面を更新してもう一度お試しください。</Alert>}

      {me && (
        <Card tone="soft">
          <Row between>
            <View>
              <T muted small>
                あなたのID
              </T>
              <T strong size={16}>
                @{me.handle}
              </T>
            </View>
            <Btn2 small title="QRコードを表示" onPress={() => setShowQr(true)} />
          </Row>
        </Card>
      )}

      <Field label="友達を探す" hint="IDで探すときは @ から入力してください(例: @sportmate_taro)。">
        <Input placeholder="ニックネーム または @ID" autoCapitalize="none" autoCorrect={false} returnKeyType="search" value={f.search} onChangeText={f.setSearch} />
      </Field>
      {f.found.data?.length === 0 && (
        <T muted>
          {f.search.trim().startsWith("@") ? "このIDのユーザーは見つかりませんでした。IDは最後まで正確に入力してください。" : "見つかりませんでした。"}
        </T>
      )}
      {f.found.data && f.found.data.length > 0 && (
        <List>
          {f.found.data.map((u) => (
            <UserRow key={u.id} user={u} handle={u.handle}>
              {friendIds.has(u.id) ? (
                <Tag>フレンド</Tag>
              ) : sentIds.has(u.id) ? (
                <Tag tone="gray">申請中</Tag>
              ) : (
                <Btn2 small primary title="申請" disabled={f.busy} onPress={() => f.request(u.id)} />
              )}
            </UserRow>
          ))}
        </List>
      )}

      {incoming.length > 0 && (
        <Stack gap={4}>
          <SectionTitle>届いたリクエスト {incoming.length}</SectionTitle>
          <List>
            {incoming.map((u) => (
              <UserRow key={u.id} user={u}>
                <Btn2 small primary title="承認" disabled={f.busy} onPress={() => f.accept(u.id)} />
                <Btn2 small title="拒否" disabled={f.busy} onPress={() => f.removeRequest(u.id)} />
              </UserRow>
            ))}
          </List>
        </Stack>
      )}

      <Stack gap={4}>
        <SectionTitle>友達 {f.friends.data?.length ?? 0}</SectionTitle>
        {f.friends.data?.length === 0 && <T muted>まだフレンドがいません。IDやニックネームで探すか、QRコードを見せて申請してもらいましょう。</T>}
        <List>
          {f.friends.data?.map((u) => (
            <UserRow key={u.id} user={u}>
              <Btn2 small title="メッセージ" onPress={() => message(u.id)} />
            </UserRow>
          ))}
        </List>
      </Stack>

      {outgoing.length > 0 && (
        <Stack gap={4}>
          <SectionTitle>申請中 {outgoing.length}</SectionTitle>
          <List>
            {outgoing.map((u) => (
              <UserRow key={u.id} user={u}>
                <Btn2 small title="取り消す" disabled={f.busy} onPress={() => f.removeRequest(u.id)} />
              </UserRow>
            ))}
          </List>
        </Stack>
      )}

      <Card tone="soft" title="友達の試合" onPress={() => go("/search?friends=1")}>
        <T muted>友達が作成・参加している試合をホームでまとめて見られます。</T>
      </Card>

      {blocks.length > 0 && (
        <Stack gap={4}>
          <SectionTitle>ブロック中 {blocks.length}</SectionTitle>
          <List>
            {blocks.map((u) => (
              <ListRow key={u.id}>
                <Avatar person={u} />
                <T style={{ flex: 1 }}>{u.nickname}</T>
                <Btn2 small title="解除" disabled={f.busy} onPress={() => f.unblock(u.id)} />
              </ListRow>
            ))}
          </List>
        </Stack>
      )}
      {showQr && me && <MyQrCode user={me} onClose={() => setShowQr(false)} />}
    </Screen>
  );
});

function UserRow({ user, handle, children }: { user: Member; handle?: string; children: ReactNode }) {
  return (
    <ListRow>
      <Pressable style={{ flex: 1, flexDirection: "row", alignItems: "center", gap: 10 }} onPress={() => go(`/users/${user.id}`)}>
        <Avatar person={user} />
        <View style={{ flex: 1 }}>
          <T>{user.nickname}</T>
          {handle && (
            <T muted small>
              @{handle}
            </T>
          )}
        </View>
      </Pressable>
      {children}
    </ListRow>
  );
}
