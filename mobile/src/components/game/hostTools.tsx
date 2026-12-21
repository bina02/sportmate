import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { coverErrorMessage } from "../../api/errors";
import { cancelGame, deleteCover, uploadCover } from "../../api/games";
import { useNow } from "../../hooks/useNow";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import type { useParticipation } from "../../hooks/useParticipation";
import { go } from "../../lib/nav";
import { pickImage } from "../../lib/photoUpload";
import type { GameDetail, Participation } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { Alert, Avatar, Btn2, Button, Card, Field, Input, Row, SectionTitle, Stack, T, Tag, TextBtn } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

/** Within this long before the start, calling off counts as a late cancellation for the host. */
const LATE_CANCEL_WITHIN_MS = 3 * 3_600_000;

/** The host calls their game off, with a note that goes to everyone in it. */
export function CancelGame({ game }: { game: GameDetail }) {
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState("");
  const queryClient = useQueryClient();
  const cancel = useMutation({
    mutationFn: () => cancelGame(game.id, note),
    onSuccess: () => setAsking(false),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });
  const now = useNow(60_000);
  const late = new Date(game.starts_at).getTime() - now <= LATE_CANCEL_WITHIN_MS;

  return (
    <>
      <TextBtn danger title="この試合を中止する" style={{ alignSelf: "flex-start" }} onPress={() => setAsking(true)} />
      {asking && (
        <Sheet title="試合を中止しますか?" onClose={() => setAsking(false)}>
          <T muted>参加者・キャンセル待ちの方全員に中止のお知らせが届きます。中止した試合は元に戻せません。</T>
          {late && <Alert>開始3時間前を過ぎているため、あなたの記録に「直前キャンセル」が1回つきます。続けられる場合は、ホストの引き継ぎもご検討ください。</Alert>}
          <Field label="参加者へのメッセージ(任意)">
            <Input multiline maxLength={200} placeholder="例: 雨のため中止します。またよろしくお願いします!" value={note} onChangeText={setNote} />
          </Field>
          {cancel.isError && <Alert>中止できませんでした。画面を更新してもう一度お試しください。</Alert>}
          <Row>
            <Button variant="danger" title="中止する" disabled={cancel.isPending} onPress={() => cancel.mutate()} style={{ flex: 1, alignSelf: "auto" }} />
            <Btn2 grow title="やめる" onPress={() => setAsking(false)} style={{ height: 54 }} />
          </Row>
        </Sheet>
      )}
    </>
  );
}

/**
 * The host's way to take a player out of the game. Asks once before acting: the player
 * cannot apply to this game again, and their seat goes to the next in line.
 */
export function RemovePlayer({ nickname, busy, onRemove }: { nickname: string; busy: boolean; onRemove: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) return <TextBtn muted title="外す" onPress={() => setAsking(true)} />;
  return (
    <View style={{ gap: 8, paddingVertical: 8, width: "100%" }} accessibilityLabel={`${nickname}さんを外す確認`}>
      <T muted>{nickname}さんをこの試合から外しますか?この試合には再度申し込めなくなり、空いた枠はキャンセル待ちの方に案内されます。</T>
      <Row>
        <Btn2 small danger title="外す" disabled={busy} onPress={onRemove} />
        <Btn2 small title="やめる" onPress={() => setAsking(false)} />
      </Row>
    </View>
  );
}

/** The host changes the photo at the top of their game, or goes back to the sport's preset. */
export function CoverEditor({ game }: { game: GameDetail }) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const change = useMutation({
    // "pick": choose and upload a photo. null: back to the sport's picture.
    mutationFn: async (choice: "pick" | null) => {
      if (!choice) return deleteCover(game.id);
      const file = await pickImage();
      return file ? uploadCover(game.id, file) : null;
    },
    onSuccess: (updated) => {
      if (!updated) return;
      queryClient.setQueryData(gameKey(game.id), updated);
      queryClient.invalidateQueries({ queryKey: ["games"] });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      setOpen(false);
    },
  });

  return (
    <>
      <Pressable style={s.coverEdit} onPress={() => setOpen(true)}>
        <Icon name="camera" size={16} color="#fff" />
        <Text style={{ color: "#fff", fontSize: 12, fontWeight: "700" }}>カバーを変更</Text>
      </Pressable>
      {open && (
        <Sheet
          title="カバー写真"
          onClose={() => {
            change.reset();
            setOpen(false);
          }}
        >
          <T muted>試合一覧と試合ページの上部に表示されます。JPEG・PNG・WebP、10MBまで。</T>
          <Button title={change.isPending ? "保存中…" : "写真をアップロード"} disabled={change.isPending} onPress={() => change.mutate("pick")} />
          {game.cover_url && <Btn2 block title="種目の写真に戻す" disabled={change.isPending} onPress={() => change.mutate(null)} />}
          {change.isError && <Alert>{coverErrorMessage(change.error)}</Alert>}
        </Sheet>
      )}
    </>
  );
}

/** The host's inbox: pending requests and, for approval games, the waitlist. */
export function HostRequests({ game, p, open }: { game: GameDetail; p: ReturnType<typeof useParticipation>; open: boolean }) {
  const roster = p.roster.data;
  if (!roster) return null;
  const pending = groupRequests(roster.pending ?? []);
  const waitlist = groupRequests(roster.waitlist ?? []);
  // Seated players asking to bring more guests: always the host's call.
  const moreGuests = roster.joined.filter((m) => m.requested_guest_count != null);
  if (pending.length === 0 && waitlist.length === 0 && moreGuests.length === 0) return null;

  return (
    <>
      {moreGuests.length > 0 && (
        <Stack>
          <SectionTitle>同行者の追加申請 {moreGuests.length}件</SectionTitle>
          {moreGuests.map((m) => (
            <Card key={m.id}>
              <T strong>{m.user.nickname}</T>
              <T muted>
                同行者 +{m.guest_count}人 → +{m.requested_guest_count}人(あと{m.requested_guest_count! - m.guest_count}枠)
              </T>
              <Row>
                <Btn2 primary grow title="承認" disabled={!open || p.busy} onPress={() => p.approveGuests(m.id)} />
                <Btn2 grow title="見送る" disabled={!open || p.busy} onPress={() => p.rejectGuests(m.id)} />
              </Row>
            </Card>
          ))}
        </Stack>
      )}
      {pending.length > 0 && (
        <Stack>
          <SectionTitle>参加申し込み {roster.pending_count}件</SectionTitle>
          {pending.map((members) => (
            <Card key={members[0].id}>
              <RequestRow members={members} />
              <Row>
                <Btn2 primary grow title="承認" disabled={!open || p.busy} onPress={() => p.approve(members[0].id)} />
                <Btn2 grow title="見送る" disabled={!open || p.busy} onPress={() => p.reject(members[0].id)} />
              </Row>
            </Card>
          ))}
          {(roster.pending?.length ?? 0) < roster.pending_count && <T muted>先に届いた{roster.pending?.length}件を表示しています。</T>}
          <T muted>プロフィールの出席率を見て承認するか決められます。</T>
        </Stack>
      )}
      {waitlist.length > 0 && (
        <Stack>
          <SectionTitle>キャンセル待ち {waitlist.length}組</SectionTitle>
          {waitlist.map((members, i) => (
            <Card key={members[0].id}>
              <Row>
                <Tag tone="warn">{i + 1}番</Tag>
                <RequestRow members={members} />
              </Row>
              {members.some((m) => m.offer_expires_at) && <T muted>空き枠を案内中</T>}
              {open &&
                members.map((m) => (
                  <Row key={m.id} between wrap>
                    <T muted>{m.user.nickname}</T>
                    <RemovePlayer nickname={m.user.nickname} busy={p.busy} onRemove={() => p.remove(m.id)} />
                  </Row>
                ))}
              {/* Approval games have no automatic order: the host picks who gets a free seat. */}
              {game.join_policy === "APPROVAL" && open && game.remaining >= members.length && (
                <Btn2 primary title="承認して参加確定" disabled={p.busy} onPress={() => p.approve(members[0].id)} />
              )}
            </Card>
          ))}
          {(roster.waitlist?.length ?? 0) < roster.waitlist_count && (
            <T muted>
              キャンセル待ち{roster.waitlist_count}人のうち、先頭の{roster.waitlist?.length}人を表示しています。
            </T>
          )}
        </Stack>
      )}
    </>
  );
}

function RequestRow({ members }: { members: Participation[] }) {
  return (
    <Row style={{ flex: 1 }}>
      <Avatar person={members[0].user} />
      <View style={{ flex: 1 }}>
        <Pressable onPress={() => go(`/users/${members[0].user.id}`)}>
          <T strong>{members.map((m) => m.user.nickname).join("、")}</T>
        </Pressable>
        {members.length > 1 && <T muted>{members.length}人で申し込み</T>}
        {members.some((m) => m.guest_count > 0) && (
          <T muted>
            同行者 +{members.reduce((sum, m) => sum + m.guest_count, 0)}人(アプリ未登録)・
            {members.reduce((sum, m) => sum + 1 + m.guest_count, 0)}枠
          </T>
        )}
        {members.some((m) => m.confirm_by) && <T muted>友達の参加確認待ち</T>}
      </View>
    </Row>
  );
}

/** People who applied together are answered together, so show them as one row. */
function groupRequests(rows: Participation[]): Participation[][] {
  const groups = new Map<string, Participation[]>();
  for (const row of rows) {
    const key = row.group_id ?? `single-${row.id}`;
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  return [...groups.values()];
}

const s = StyleSheet.create({
  coverEdit: {
    position: "absolute",
    top: 12,
    right: 12,
    zIndex: 2,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    height: 32,
    paddingHorizontal: 12,
    borderRadius: 16,
    backgroundColor: "rgba(0,0,0,0.45)",
  },
});
