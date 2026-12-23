import * as Clipboard from "expo-clipboard";
import { Redirect, useLocalSearchParams, usePathname } from "expo-router";
import { useState } from "react";
import { useNow } from "../../../hooks/useNow";
import { Linking, RefreshControl, Share, StyleSheet, View } from "react-native";
import { participationErrorMessage } from "../../../api/errors";
import { BookingAction } from "../../../components/game/BookingAction";
import { viewerStatus } from "../../../lib/gameStatus";
import { standingOf } from "../../../lib/myStanding";
import { Sheet } from "../../../ui/Sheet";
import { GameDetailsSheet } from "../../../components/game/GameDetailsSheet";
import { GameHero } from "../../../components/game/GameHero";
import { GameInfoCard } from "../../../components/game/GameInfoCard";
import { HostTransferPanel } from "../../../components/game/HostTransferPanel";
import { EditGame } from "../../../components/game/EditGame";
import { CancelGame, CoverEditor, HostRequests, RemovePlayer } from "../../../components/game/hostTools";
import { JoinSheet } from "../../../components/game/JoinSheet";
import { HostGuests } from "../../../components/game/HostGuests";
import { MyStatus } from "../../../components/game/MyStatus";
import { UrgentCall } from "../../../components/game/UrgentCall";
import { VenueMap } from "../../../components/place/PlacePicker";
import { useAuth } from "../../../hooks/useAuth";
import { useGameDetail } from "../../../hooks/useGameDetail";
import { useParticipation } from "../../../hooks/useParticipation";
import { webUrl } from "../../../lib/config";
import { CANCEL_REASON_MESSAGES } from "../../../lib/labels";
import { go } from "../../../lib/nav";
import { checkInWindow, formatGameTime, formatTimeRange } from "../../../lib/time";
import { usePhoneGate } from "../../../phone/PhoneVerification";
import type { GameDetail } from "../../../types/api";
import { Icon } from "../../../ui/Icon";
import { Alert, Avatar, Btn2, Button, Card, Empty, List, ListRow, Loading, Row, T, Tag } from "../../../ui/kit";
import { LineMark, XMark } from "../../../ui/marks";
import { Screen } from "../../../ui/Screen";
import { C } from "../../../ui/theme";

export default function GameDetailScreen() {
  const params = useLocalSearchParams<{ id: string; code?: string }>();
  const id = Number(params.id);
  const { data: game, isPending, isError, refetch, isRefetching } = useGameDetail(id);
  // Check-in codes used to link here; they belong to the check-in screen.
  if (params.code) return <Redirect href={{ pathname: "/games/[id]/check-in", params: { id: String(id), code: params.code } }} />;

  // An address that is not a game number (/games/abc) is never fetched.
  if (isError || !Number.isInteger(id)) {
    return (
      <Screen title="試合詳細" back>
        <Empty>試合が見つかりませんでした。</Empty>
      </Screen>
    );
  }
  if (isPending) {
    return (
      <Screen title="試合詳細" back>
        <Loading />
      </Screen>
    );
  }
  return <GameDetailView game={game} refreshing={isRefetching} onRefresh={() => void refetch()} />;
}

function GameDetailView({ game, refreshing, onRefresh }: { game: GameDetail; refreshing: boolean; onRefresh: () => void }) {
  const { user } = useAuth();
  const pathname = usePathname();
  const { created, coverFailed } = useLocalSearchParams<{ created?: string; coverFailed?: string }>();
  const p = useParticipation(game.id);
  const [joining, setJoining] = useState(false);
  const { requireVerifiedPhone } = usePhoneGate();
  const [showMembers, setShowMembers] = useState(false);
  const [showDetails, setShowDetails] = useState(false);
  // The viewer's own entry in a sheet; "leave" opens it on the question whether to leave.
  const [managing, setManaging] = useState<"view" | "leave" | null>(null);

  const roster = p.roster.data;
  const isHost = user?.id === game.host.id;
  const open = (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at) > new Date();
  const me = roster?.me ?? null;
  // A friend who was brought along is not in yet: no chat or check-in until they say yes.
  const seated = (me?.status === "JOINED" && !me.confirm_by) || isHost;
  const coords = game.venue?.lat && game.venue.lng ? game.venue : game.location;
  const mapUrl = coords ? `https://www.google.com/maps/search/?api=1&query=${coords.lat},${coords.lng}` : null;

  const mine = !!me && !!user && !isHost && game.status !== "CANCELLED";
  const standing = mine ? standingOf(me) : null;
  // Until the roster is here, a signed-in viewer may turn out to be in the game.
  const status =
    user && !roster
      ? null
      : viewerStatus(game, { me, isHost, lineGoesFirst: roster?.line_goes_first, pendingCount: roster?.pending_count });

  const seatsNote = roster && [
    roster.waitlist_count > 0 && `キャンセル待ち${roster.waitlist_count}人`,
    roster.pending_count > 0 && `承認待ち${roster.pending_count}人`,
  ].filter(Boolean).join("・");

  // A sheet stays above the next screen, so it closes first.
  const openProfile = (id: number) => {
    setShowMembers(false);
    go(`/users/${id}`);
  };

  let footer = null;
  if (seated && game.status !== "CANCELLED") {
    footer = (
      <Row>
        {standing && open && <Btn2 title="参加管理" onPress={() => setManaging("view")} style={{ height: 54, paddingHorizontal: 18 }} />}
        <Button title="チャットを開く" icon="chat" onPress={() => go(`/games/${game.id}/chat`)} style={{ flex: 1 }} />
      </Row>
    );
  } else if (standing && open) {
    const side = { height: 54, paddingHorizontal: 22 };
    footer =
      standing.kind === "answer" ? (
        <Row>
          <Btn2 title="断る" disabled={p.busy} onPress={() => p.leave()} style={side} />
          <Button title="参加する" disabled={p.busy} onPress={() => requireVerifiedPhone(p.confirm)} style={{ flex: 1 }} />
        </Row>
      ) : standing.kind === "offer" ? (
        <Row>
          <Btn2 title="見送る" disabled={p.busy} onPress={() => setManaging("leave")} style={side} />
          <Button title="承諾して参加確定" disabled={p.busy} onPress={p.acceptOffer} style={{ flex: 1, backgroundColor: C.action }} textStyle={{ color: C.bg }} />
        </Row>
      ) : (
        <Btn2 block title="申し込みを取り消す" disabled={p.busy} onPress={() => setManaging("leave")} style={{ height: 52 }} textStyle={{ color: C.text2 }} />
      );
  } else if (!user && open) {
    footer = <Button title="ログインして参加する" onPress={() => go(`/login?from=${encodeURIComponent(pathname)}`)} />;
  } else if (user && !me && open && roster) {
    footer = (
      <Button
        title={game.remaining === 0 || roster.line_goes_first ? "キャンセル待ちに登録" : `参加申し込み・残り${game.remaining}枠`}
        onPress={() => requireVerifiedPhone(() => setJoining(true))}
      />
    );
  }

  return (
    <Screen
      title="試合詳細"
      back
      footer={footer}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={C.muted} />}
    >
      <GameHero game={game}>
        {isHost && (game.status === "OPEN" || game.status === "CONFIRMED") && <CoverEditor game={game} />}
      </GameHero>

      {coverFailed && !game.cover_url && <Alert>カバー写真をアップロードできませんでした。写真右上の「カバーを変更」からもう一度お試しください。</Alert>}
      {game.status === "CANCELLED" && game.cancel_reason && (
        <Card tone="danger" title="この試合は中止になりました">
          <T muted>{CANCEL_REASON_MESSAGES[game.cancel_reason]}</T>
          {game.cancel_note && <T style={{ marginTop: 6 }}>「{game.cancel_note}」</T>}
        </Card>
      )}
      {game.blocked_user_joined && <Alert>ブロックしたユーザーが参加中です。</Alert>}

      {created && <PublishedCard game={game} />}

      {roster && <UrgentCall game={game} isHost={isHost} seated={seated} />}
      {me?.status === "JOINED" && !me.confirm_by && game.status !== "CANCELLED" && <CheckInEntry game={game} substitute={me.is_substitute} />}
      <GameInfoCard
        game={{ ...game, place_name: game.venue?.name ?? game.place_name }}
        status={status}
        onStatus={standing ? () => setManaging("view") : undefined}
        onMap={mapUrl ? () => Linking.openURL(mapUrl) : undefined}
        onMembers={roster ? () => setShowMembers(true) : undefined}
        seatsNote={seatsNote}
        host={game.host.nickname}
        onHost={user ? () => go(`/users/${game.host.id}`) : undefined}
        onDetails={() => setShowDetails(true)}
        detailsNote={game.notes ? "持ち物・ルール・参加条件" : "参加条件・最少人数・会場"}
      />

      {!joining && !managing && p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}

      {isHost && <HostRequests game={game} p={p} open={open} />}
      {isHost && open && game.booking_status === "PENDING" && <BookingAction game={game} />}
      {isHost && open && <EditGame game={game} />}
      {isHost && roster && game.status !== "CANCELLED" && (
        <HostGuests guests={me?.guest_count ?? 0} seatsLeft={game.capacity - game.current_count} open={open} busy={p.busy} onChange={(n) => p.setGuests(n)} />
      )}
      {roster && <HostTransferPanel game={game} joined={roster.joined} open={open} />}
      {isHost && open && <CancelGame game={game} />}

      {joining && <JoinSheet game={game} p={p} onClose={() => setJoining(false)} />}
      {managing && standing && me && (
        <Sheet title={standing.kind === "joined" ? "参加管理" : "申し込みの管理"} onClose={() => setManaging(null)}>
          <MyStatus
            me={me}
            group={roster?.my_group ?? []}
            open={open}
            busy={p.busy}
            onLeave={() => p.leave(() => setManaging(null))}
            onAccept={p.acceptOffer}
            onConfirm={() => {
              setManaging(null);
              requireVerifiedPhone(p.confirm);
            }}
            onReduceGuests={(n) => p.reduceGuests(n)}
            maxGuests={game.max_group_size - 1}
            asking={managing === "leave"}
          />
          {p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}
        </Sheet>
      )}
      {showMembers && roster && (
        <Sheet
          title={`参加者 ${roster.joined.reduce((sum, x) => sum + 1 + x.guest_count, 0)}人`}
          onClose={() => setShowMembers(false)}
        >
          <List>
            {roster.joined.map((x) => (
              <View key={x.id} style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                <ListRow style={{ flex: 1 }} onPress={user ? () => openProfile(x.user.id) : undefined}>
                  <Avatar person={x.user} />
                  <T style={{ flex: 1 }}>
                    {x.user.nickname}
                    {x.guest_count > 0 && <T muted> +{x.guest_count}</T>}
                  </T>
                  {x.user.id === game.host.id && <Tag>ホスト</Tag>}
                  {user && x.is_substitute && <Tag tone="warn">急募</Tag>}
                  {user && x.confirm_by && <Tag tone="gray">確認待ち</Tag>}
                </ListRow>
                {isHost && open && x.user.id !== game.host.id && <RemovePlayer nickname={x.user.nickname} busy={p.busy} onRemove={() => p.remove(x.id)} />}
              </View>
            ))}
          </List>
        </Sheet>
      )}
      {showDetails && (
        <GameDetailsSheet game={game} onClose={() => setShowDetails(false)}>
          {coords && <VenueMap at={{ lat: Number(coords.lat), lng: Number(coords.lng) }} name={game.venue?.name ?? game.place_name} />}
        </GameDetailsSheet>
      )}
    </Screen>
  );
}

/** Where check-in stands for a seated player, with the way to the check-in screen. */
function CheckInEntry({ game, substitute }: { game: GameDetail; substitute: boolean }) {
  const now = useNow();
  const usual = checkInWindow(game.starts_at);
  const opens = usual.opens;
  // A substitute arrives during the game and checks in until it ends.
  const closes = substitute ? new Date(game.ends_at).getTime() : usual.closes;
  // After the window, the same screen collects answers about who was there.
  const reviewUntil = new Date(game.ends_at).getTime() + 24 * 3_600_000;
  // Shown from the day before; until then the game's time on the card is enough.
  if (game.status === "FINISHED" || now > reviewUntil || now < opens - 24 * 3_600_000) return null;
  const open = now >= opens && now <= closes;
  return (
    <Card tone={open ? "accent" : undefined} onPress={() => go(`/games/${game.id}/check-in`)}>
      <Row between>
        <View style={{ flex: 1 }}>
          <T strong style={open ? { color: C.primaryStrong } : undefined}>
            {now > closes ? "出席の確認" : "チェックイン"}
          </T>
          <T muted>
            {now > closes ? "チェックインしていない参加者が来ていたか回答できます" : `${formatTimeRange(new Date(opens).toISOString(), new Date(closes).toISOString())}に会場で`}
          </T>
        </View>
        <Btn2 small primary={open} title={open ? "チェックイン" : "開く"} onPress={() => go(`/games/${game.id}/check-in`)} />
      </Row>
    </Card>
  );
}

/** Right after posting: share the game on LINE or X, or copy its link. */
function PublishedCard({ game }: { game: GameDetail }) {
  const [copied, setCopied] = useState(false);
  const url = webUrl(`/games/${game.id}`);
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  const text = `${game.title}\n${when}\n${url}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  const post = `${game.title}\n${when}\n${hashtag}`;
  return (
    <Card gap={14}>
      <Row style={{ alignItems: "flex-start", gap: 12 }}>
        <View style={s.publishedIcon}>
          <Icon name="check" size={18} color={C.success} />
        </View>
        <View style={{ flex: 1 }}>
          <T strong>試合を公開しました</T>
          <T muted small style={{ marginTop: 2, lineHeight: 18 }}>
            {game.current_count > 1
              ? `一緒に行く${game.current_count - 1}人に参加確認の通知を送りました。30分以内に確認されると確定します。`
              : "SNSで共有して参加者を集めましょう"}
          </T>
        </View>
      </Row>
      <Row>
        <Btn2
          grow
          title="LINEで共有"
          left={<LineMark />}
          style={{ backgroundColor: "#06c755", borderColor: "#06c755" }}
          textStyle={{ color: "#fff", fontWeight: "700" }}
          onPress={() => Linking.openURL(`https://line.me/R/share?text=${encodeURIComponent(text)}`)}
        />
        <Btn2
          grow
          title="Xで共有"
          left={<XMark />}
          style={{ backgroundColor: "#000" }}
          textStyle={{ color: "#fff", fontWeight: "700" }}
          onPress={() => Linking.openURL(`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`)}
        />
      </Row>
      <Row>
        <Btn2
          grow
          icon="share"
          title={copied ? "コピーしました" : "リンクをコピー"}
          onPress={() => Clipboard.setStringAsync(url).then(() => setCopied(true))}
        />
        <Btn2 grow title="その他で共有" onPress={() => Share.share({ message: text })} />
      </Row>
    </Card>
  );
}

const s = StyleSheet.create({
  publishedIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: C.successSoft, alignItems: "center", justifyContent: "center" },
});
