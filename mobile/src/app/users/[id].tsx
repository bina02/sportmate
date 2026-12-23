import { router, useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";
import { openDm } from "../../api/chat";
import { AttendanceCard, isMinorStudent } from "../../components/AttendanceCard";
import { BioSection } from "../../components/profile/BioSection";
import { signedIn } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { useUserProfile } from "../../hooks/useFriends";
import { useReferenceData } from "../../hooks/useReferenceData";
import { AGE_GROUP_LABELS, SKILL_LEVEL_LABELS } from "../../lib/labels";
import { go } from "../../lib/nav";
import { MenuDivider, MenuRow, REPORTED, ReportSheet } from "../../components/report/ReportSheet";
import { Alert, Avatar, Btn2, Button, Chip, Empty, Field, IconButton, Loading, Row, Stack, T, Tag, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { Sheet } from "../../ui/Sheet";
import { useToast } from "../../ui/Toast";
import { C } from "../../ui/theme";

/** Another player's profile, with the friend actions, and reporting and blocking in ⋯. */
export default signedIn(function UserScreen() {
  const id = Number(useLocalSearchParams<{ id: string }>().id);
  const { user: me } = useAuth();
  const { sports } = useReferenceData();
  const u = useUserProfile(id);
  const [blocking, setBlocking] = useState(false);
  const [menu, setMenu] = useState(false);
  const [reporting, setReporting] = useState(false);
  const { toast, show: showToast } = useToast();
  const profile = u.profile.data;

  if (u.profile.isError) {
    return (
      <Screen title="プロフィール" back>
        <Empty>ユーザーが見つかりませんでした。</Empty>
      </Screen>
    );
  }
  if (!profile) {
    return (
      <Screen title="プロフィール" back>
        <Loading />
      </Screen>
    );
  }
  const isMe = me?.id === profile.id;
  const sportName = (code: string) => sports.find((sp) => sp.code === code)?.name ?? code;
  const message = async () => go(`/messages/${(await openDm(id)).id}`);
  const wide = { alignSelf: "stretch" } as const;

  let action: ReactNode;
  if (isMe) {
    action = <Btn2 block title="プロフィールを編集" onPress={() => go("/profile/edit")} />;
  } else if (profile.friendship === "FRIENDS") {
    action = (
      <Stack style={{ alignItems: "center" }}>
        <Button title="メッセージを送る" onPress={message} style={wide} />
        <TextBtn muted title="フレンドを解除" disabled={u.busy} onPress={() => u.unfriend(id)} />
      </Stack>
    );
  } else if (profile.friendship === "REQUEST_RECEIVED") {
    action = (
      <Row>
        <Btn2 primary grow title="フレンド申請を承認" disabled={u.busy} onPress={() => u.accept(id)} />
        <Btn2 grow title="見送る" disabled={u.busy} onPress={() => u.removeRequest(id)} />
      </Row>
    );
  } else if (profile.friendship === "REQUEST_SENT") {
    action = (
      <Stack style={{ alignItems: "center" }}>
        <Button title="フレンド申請中" disabled style={wide} />
        <TextBtn muted title="申請を取り消す" disabled={u.busy} onPress={() => u.removeRequest(id)} />
      </Stack>
    );
  } else {
    action = <Button title="フレンド申請" disabled={u.busy} onPress={() => u.request(id)} />;
  }

  return (
    <Screen title="プロフィール" back actions={!isMe && <IconButton name="more" label="メニュー" onPress={() => setMenu(true)} />} footer={action}>
      <Row gap={14}>
        <Avatar person={profile} size="lg" />
        <View style={{ flex: 1, gap: 2 }}>
          <Row gap={6} wrap>
            <Text style={s.name}>{profile.nickname}</Text>
            {isMinorStudent(profile.age_group) && <Tag tone="gray">{AGE_GROUP_LABELS[profile.age_group]}</Tag>}
            {profile.friendship === "FRIENDS" && <Tag>フレンド</Tag>}
          </Row>
          <T muted>@{profile.handle}</T>
          <T muted>{profile.home_area ?? "エリア未設定"}</T>
        </View>
      </Row>
      <BioSection bio={profile.bio} editable={isMe} />
      {profile.sports.length > 0 && (
        <Field label="種目別レベル">
          <Row wrap>
            {profile.sports.map((sp) => (
              <Chip key={sp.sport} label={`${sportName(sp.sport)}・${SKILL_LEVEL_LABELS[sp.skill_level]}`} />
            ))}
          </Row>
        </Field>
      )}
      <AttendanceCard title="信頼度" attendance={profile.attendance} />
      <T muted>承認制の試合では、ホストがこの記録を見て承認するか決めます。</T>
      {u.error && <Alert>操作できませんでした。もう一度お試しください。</Alert>}

      {menu && (
        <Sheet title={`${profile.nickname}さん`} onClose={() => setMenu(false)}>
          <MenuRow
            icon="flag"
            label="通報する"
            danger
            onPress={() => {
              setMenu(false);
              setReporting(true);
            }}
          />
          <MenuDivider />
          <MenuRow
            icon="ban"
            label="ブロックする"
            onPress={() => {
              setMenu(false);
              setBlocking(true);
            }}
          />
        </Sheet>
      )}
      {reporting && (
        <ReportSheet
          target={profile}
          onClose={() => setReporting(false)}
          onReported={(blocked) => {
            setReporting(false);
            // A blocked profile is hidden: go back to the friends list, as blocking does.
            if (blocked) router.replace({ pathname: "/friends", params: { toast: "reported" } });
            else showToast(REPORTED);
          }}
        />
      )}
      {toast}
      {blocking && (
        <Sheet title={`${profile.nickname}さんをブロック`} onClose={() => setBlocking(false)}>
          <T muted>
            ブロックすると、お互いのプロフィールが見えなくなり、フレンドは解除されます。この人がホストの試合は一覧に表示されず、メッセージは折りたたんで表示されます。相手には通知されません。
          </T>
          <Button
            variant="warn"
            title="ブロックする"
            disabled={u.busy}
            onPress={() => {
              u.block(id);
              setBlocking(false);
              router.replace("/friends");
            }}
          />
          <Btn2 block title="やめる" onPress={() => setBlocking(false)} />
        </Sheet>
      )}
    </Screen>
  );
});

const s = StyleSheet.create({ name: { color: C.text, fontSize: 20, fontWeight: "700" } });
