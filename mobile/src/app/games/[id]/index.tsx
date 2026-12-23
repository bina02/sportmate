import * as Clipboard from "expo-clipboard";
import { Redirect, useLocalSearchParams, usePathname } from "expo-router";
import { useState } from "react";
import { useNow } from "../../../hooks/useNow";
import { Linking, Pressable, RefreshControl, Share, StyleSheet, Text, View } from "react-native";
import { participationErrorMessage } from "../../../api/errors";
import { GameTags, SeatBar, seatSummary } from "../../../components/GameCard";
import { BookingNotice } from "../../../components/game/BookingNotice";
import { InfoRow } from "../../../components/game/GameTabs";
import { GameProgress } from "../../../components/game/GameProgress";
import { gameProgress } from "../../../lib/gameProgress";
import { standingOf } from "../../../lib/myStanding";
import { Sheet } from "../../../ui/Sheet";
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
import { BOOKING_STATUS_LABELS, CANCEL_REASON_MESSAGES, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../../../lib/labels";
import { go } from "../../../lib/nav";
import { checkInWindow, formatDate, formatGameTime, formatTimeRange } from "../../../lib/time";
import { usePhoneGate } from "../../../phone/PhoneVerification";
import type { GameDetail } from "../../../types/api";
import { Icon } from "../../../ui/Icon";
import { Alert, Avatar, Btn2, Button, Card, Empty, Facts, List, ListRow, Loading, Row, T, Tag, TextBtn } from "../../../ui/kit";
import { LineMark, XMark } from "../../../ui/marks";
import { Screen } from "../../../ui/Screen";
import { SportCover } from "../../../ui/SportCover";
import { C, PAD } from "../../../ui/theme";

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
  const [managing, setManaging] = useState(false);

  const roster = p.roster.data;
  const isHost = user?.id === game.host.id;
  const open = (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at) > new Date();
  const me = roster?.me ?? null;
  // A friend who was brought along is not in yet: no chat or check-in until they say yes.
  const seated = (me?.status === "JOINED" && !me.confirm_by) || isHost;
  const seats = seatSummary(game);
  const coords = game.venue?.lat && game.venue.lng ? game.venue : game.location;
  const mapUrl = coords ? `https://www.google.com/maps/search/?api=1&query=${coords.lat},${coords.lng}` : null;

  // Simply seated: the details of the seat move into the 参加管理 sheet.
  const settled =
    !!me && !!user && !isHost && game.status !== "CANCELLED" && me.status === "JOINED" && !me.confirm_by && !me.offer_expires_at;
  const progress = gameProgress(game, seated, me && standingOf(me));

  let footer = null;
  if (seated && game.status !== "CANCELLED") {
    footer = (
      <Row>
        {settled && open && <Btn2 title="参加管理" onPress={() => setManaging(true)} style={{ height: 54, paddingHorizontal: 18 }} />}
        <Button title="チャットを開く" icon="chat" onPress={() => go(`/games/${game.id}/chat`)} style={{ flex: 1 }} />
      </Row>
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
      <SportCover sport={game.sport} photo={game.cover_url} variant="hero" style={{ marginHorizontal: -PAD, marginTop: -16 }}>
        {isHost && (game.status === "OPEN" || game.status === "CONFIRMED") && <CoverEditor game={game} />}
        <View style={s.heroText}>
          <GameTags game={game} />
          <Text style={s.heroTitle}>{game.title}</Text>
          {game.tagline && <Text style={{ fontSize: 14, lineHeight: 21, color: "#fff" }}>{game.tagline}</Text>}
        </View>
      </SportCover>

      {coverFailed && !game.cover_url && <Alert>カバー写真をアップロードできませんでした。写真右上の「カバーを変更」からもう一度お試しください。</Alert>}
      {game.status === "CANCELLED" && game.cancel_reason && (
        <Card tone="danger" title="この試合は中止になりました">
          <T muted>{CANCEL_REASON_MESSAGES[game.cancel_reason]}</T>
          {game.cancel_note && <T style={{ marginTop: 6 }}>「{game.cancel_note}」</T>}
        </Card>
      )}
      {game.blocked_user_joined && <Alert>ブロックしたユーザーが参加中です。</Alert>}

      {created && <PublishedCard game={game} />}

      <View style={{ flexDirection: "row", gap: 8 }}>
        <Card gap={2} style={s.chip}>
          <Icon name="calendar" size={16} color={C.primaryStrong} />
          <T strong style={{ marginTop: 4 }}>{formatDate(game.starts_at)}</T>
          <T muted small>{formatTimeRange(game.starts_at, game.ends_at)}</T>
        </Card>
        <Card gap={2} style={s.chip} onPress={mapUrl ? () => Linking.openURL(mapUrl) : undefined}>
          <Icon name="pin" size={16} color={C.primaryStrong} />
          <T strong numberOfLines={1} style={{ marginTop: 4 }}>{game.area ?? game.place_name}</T>
          <T muted small numberOfLines={1}>{game.venue?.name ?? game.place_name}</T>
        </Card>
        <Card gap={2} style={s.chip}>
          <Icon name="users" size={16} color={C.primaryStrong} />
          <T strong style={{ marginTop: 4 }}>
            {game.current_count} / {game.capacity}人
          </T>
          {seats.left ? <T small style={{ color: seats.full ? C.warn : C.muted }}>{seats.left}</T> : <SeatBar game={game} />}
        </Card>
      </View>

      {progress ? (
        <GameProgress progress={progress}>
          {game.booking_status === "PENDING" && <BookingNotice game={game} isHost={isHost} actionOnly />}
        </GameProgress>
      ) : (
        game.booking_status === "PENDING" && (game.status === "OPEN" || game.status === "CONFIRMED") && <BookingNotice game={game} isHost={isHost} />
      )}

      {roster && <UrgentCall game={game} isHost={isHost} seated={seated} />}
      {me?.status === "JOINED" && !me.confirm_by && game.status !== "CANCELLED" && <CheckInEntry game={game} substitute={me.is_substitute} />}
      {settled && me && (
        <Card onPress={() => setManaging(true)} style={[s.rowCard, s.seatCard]}>
          <View style={s.check}>
            <Icon name="check" size={13} color={C.bg} strokeWidth={3} />
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            <T strong>参加確定・あなた{me.guest_count > 0 ? `＋同行者${me.guest_count}人` : ""}</T>
            <T muted small>
              {me.requested_guest_count != null
                ? `同行者を+${me.requested_guest_count}人に増やす申請中(ホストの承認待ち)`
                : me.guest_count > 0
                  ? "来られない同行者はあなたの無断欠席になります"
                  : "キャンセルや同行者の変更は「参加管理」から"}
            </T>
          </View>
          <Icon name="chevron" size={16} color={C.faint} />
        </Card>
      )}
      {managing && me && (
        <Sheet title="参加管理" onClose={() => setManaging(false)}>
          <MyStatus
            me={me}
            group={roster?.my_group ?? []}
            open={open}
            busy={p.busy}
            onLeave={() => p.leave(() => setManaging(false))}
            onAccept={p.acceptOffer}
            onConfirm={() => requireVerifiedPhone(p.confirm)}
            onReduceGuests={(n) => p.reduceGuests(n)}
            maxGuests={game.max_group_size - 1}
          />
          {p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}
        </Sheet>
      )}
      {!settled && me && user && !isHost && game.status !== "CANCELLED" && (
        <MyStatus
          me={me}
          group={roster?.my_group ?? []}
          open={open}
          busy={p.busy}
          onLeave={() => p.leave()}
          onAccept={p.acceptOffer}
          onConfirm={() => requireVerifiedPhone(p.confirm)}
          onReduceGuests={(n) => p.reduceGuests(n)}
          maxGuests={game.max_group_size - 1}
        />
      )}
      {isHost && game.status !== "CANCELLED" && <Alert tone="info">あなたはこの試合のホストです。</Alert>}
      {isHost && open && <EditGame game={game} />}
      {isHost && roster && game.status !== "CANCELLED" && (
        <HostGuests guests={me?.guest_count ?? 0} seatsLeft={game.capacity - game.current_count} open={open} busy={p.busy} onChange={(n) => p.setGuests(n)} />
      )}
      <Card onPress={user ? () => go(`/users/${game.host.id}`) : undefined} style={s.rowCard}>
        <Avatar person={game.host} />
        <View style={{ flex: 1, gap: 2 }}>
          <T strong>
            {game.host.nickname} <T muted small>ホスト</T>
          </T>
          <T muted small>出席率とノーショー記録はプロフィールで確認できます</T>
        </View>
        {user && <Icon name="chevron" size={16} color={C.faint} />}
      </Card>

      {!joining && !managing && p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}

      <Card gap={0} style={{ paddingVertical: 4 }}>
        <InfoRow
          icon="pin"
          title={game.venue?.name ?? game.place_name}
          sub={[game.area, game.venue?.address].filter(Boolean).join("・") || undefined}
          action={mapUrl ? <TextBtn small title="地図" onPress={() => Linking.openURL(mapUrl)} /> : undefined}
        />
        <InfoRow icon="yen" title={game.fee_note ?? "参加費の記載なし"} />
        <InfoRow icon="star" title={GAME_LEVEL_LABELS[game.skill_level]} />
        <InfoRow
          icon="users"
          last
          title={JOIN_POLICY_LABELS[game.join_policy]}
          sub={
            game.max_group_size > 1
              ? `同行者(未登録の友達)は1人につき${game.max_group_size - 1}人まで${game.guests_need_approval && game.join_policy === "FREE" ? "・同行者つきは承認制" : ""}`
              : "同行者なし・1人ずつの申し込みのみ"
          }
        />
      </Card>
      {coords && <VenueMap at={{ lat: Number(coords.lat), lng: Number(coords.lng) }} name={game.venue?.name ?? game.place_name} />}

      <Card>
        <Facts
          rows={[
            game.min_players ? ["最少人数", `${game.min_players}人(24時間前に判定)`] : null,
            [
              "会場予約",
              <View key="booking" style={{ alignItems: "flex-end", gap: 2 }}>
                <T style={{ fontSize: 14, textAlign: "right" }}>
                  {game.booking_status === "PENDING" ? `未予約(${BOOKING_STATUS_LABELS.PENDING})` : BOOKING_STATUS_LABELS[game.booking_status]}
                  {game.court_no ? `・コート ${game.court_no}` : ""}
                </T>
                {game.venue?.booking_url && <TextBtn small title="施設の予約ページ" onPress={() => Linking.openURL(game.venue!.booking_url!)} />}
              </View>,
            ],
          ]}
        />
      </Card>

      {game.notes && (
        <Card title="持ち物・ルール">
          <T selectable>{game.notes}</T>
        </Card>
      )}

      {roster && (
        <View style={{ gap: 8 }}>
          <Pressable style={{ flexDirection: "row", alignItems: "center", gap: 8, minHeight: 44 }} onPress={() => setShowMembers((v) => !v)}>
            <View style={{ flexDirection: "row" }}>
              {roster.joined.slice(0, 5).map((x, i) => (
                <Avatar key={x.id} person={x.user} size="sm" style={{ marginLeft: i === 0 ? 0 : -6, borderWidth: 2, borderColor: C.bg }} />
              ))}
            </View>
            <T muted style={{ flex: 1 }}>
              参加者{roster.joined.reduce((sum, x) => sum + 1 + x.guest_count, 0)}人を{showMembers ? "閉じる" : "見る"}
              {roster.waitlist_count > 0 && `・キャンセル待ち${roster.waitlist_count}人`}
              {roster.pending_count > 0 && `・承認待ち${roster.pending_count}人`}
            </T>
          </Pressable>
          {showMembers && (
            <List>
              {roster.joined.map((x) => (
                <View key={x.id} style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                  <ListRow style={{ flex: 1 }} onPress={user ? () => go(`/users/${x.user.id}`) : undefined}>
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
          )}
        </View>
      )}

      {isHost && <HostRequests game={game} p={p} open={open} />}
      {roster && <HostTransferPanel game={game} joined={roster.joined} open={open} />}
      {isHost && open && <CancelGame game={game} />}

      {joining && <JoinSheet game={game} p={p} onClose={() => setJoining(false)} />}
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
  chip: { flex: 1, minWidth: 0, paddingVertical: 11, paddingHorizontal: 10 },
  rowCard: { flexDirection: "row", alignItems: "center", gap: 12 },
  seatCard: { borderColor: `${C.success}5a` },
  check: { width: 22, height: 22, borderRadius: 11, backgroundColor: C.success, alignItems: "center", justifyContent: "center" },
  heroText: { position: "absolute", left: PAD, right: PAD, bottom: 14, gap: 8 },
  heroTitle: { fontSize: 25, lineHeight: 33, fontWeight: "900", color: "#fff" },
  publishedIcon: { width: 36, height: 36, borderRadius: 11, backgroundColor: C.successSoft, alignItems: "center", justifyContent: "center" },
});
