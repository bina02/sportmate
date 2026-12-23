import { LinearGradient } from "expo-linear-gradient";
import { useState } from "react";
import { Linking, Pressable, StyleSheet, View } from "react-native";
import { PARTICIPATION_STATUS_LABELS } from "../../lib/labels";
import { standingOf } from "../../lib/myStanding";
import { checkInWindow, formatDate, formatTime, formatTimeRange } from "../../lib/time";
import type { GameDetail, Participation } from "../../types/api";
import { Icon, type IconName } from "../../ui/Icon";
import { Btn2, Button, Card, Row, T, TextBtn } from "../../ui/kit";
import { SportCover } from "../../ui/SportCover";
import { C } from "../../ui/theme";
import { STANDING_COLORS, StandingHeader } from "./StandingHeader";

type Props = {
  me: Participation;
  group: Participation[];
  open: boolean;
  busy: boolean;
  onLeave: () => void;
  onAccept: () => void;
  onConfirm: () => void;
  /** Bring fewer guests (at once), or ask the host for more. */
  onReduceGuests: (guests: number) => void;
  /** The most guests one player may bring to this game. */
  maxGuests: number;
  /** Open on the question whether to leave. */
  asking?: boolean;
  /** With the game, a seated player gets its photo, a big check and the facts for the day. */
  game?: GameDetail;
  mapUrl?: string | null;
};

/** The viewer's own entry: an invitation to answer, a held seat to accept, and leaving. */
export function MyStatus({ me, group, open, busy, onLeave, onAccept, onConfirm, onReduceGuests, maxGuests, asking = false, game, mapUrl }: Props) {
  const [confirming, setConfirming] = useState(asking);
  const [reducing, setReducing] = useState(false);
  const others = group.filter((m) => m.id !== me.id);
  const invited = !!me.confirm_by;
  // A seated player may ask the host for more guests; anyone may bring fewer at once.
  const canAskMore = me.status === "JOINED" && !invited && maxGuests > me.guest_count;
  const guestChoices = Array.from({ length: (canAskMore ? maxGuests : me.guest_count - 1) + 1 }, (_, n) => n).filter(
    (n) => n !== me.guest_count,
  );
  const standing = standingOf(me);
  // Coloured by where the player stands: the same colour as its label.
  const colors = standing && STANDING_COLORS[standing.kind];
  const cardStyle = colors && { backgroundColor: colors.bg, borderColor: colors.line };

  if (invited) {
    // Brought along by a friend (or listed by the host): nothing is final until they say yes.
    const by = others.length > 0 ? `${others.map((m) => m.user.nickname).join("、")}さん` : "ホスト";
    return (
      <Card tone="soft" style={cardStyle}>
        {standing && <StandingHeader standing={standing} />}
        <T strong>{formatTime(me.confirm_by!)}までに回答</T>
        <T muted>{by}があなたを一緒に申し込みました。参加するなら確認してください。回答がないと枠は自動で解放されます。断っても記録は残りません。</T>
        {me.status !== "JOINED" && (
          <T muted>
            今の状態: {PARTICIPATION_STATUS_LABELS[me.status]}
            {me.status === "WAITLISTED" && me.waitlist_position ? `・${me.waitlist_position}番目` : ""}
          </T>
        )}
        {open && (
          <Row>
            <Btn2 primary grow title="参加する" disabled={busy} onPress={onConfirm} />
            <Btn2 grow title="断る" disabled={busy} onPress={onLeave} />
          </Row>
        )}
      </Card>
    );
  }

  // A seat that is theirs: celebrated, with what they need for the day; the rest stays below.
  const seatedLook = standing?.kind === "joined" && game;
  return (
    <Card tone="soft" style={seatedLook ? s.seatedPanel : cardStyle}>
      {seatedLook ? <SeatedHero game={game} mapUrl={mapUrl} /> : standing && <StandingHeader standing={standing} />}
      {me.offer_expires_at ? (
        <>
          <T strong>{formatTime(me.offer_expires_at)}までに承諾</T>
          <T muted>時間を過ぎると次の方に案内されます。見送っても記録は残りません。</T>
          <Button variant="warn" title="承諾して参加確定" style={!busy && colors && { backgroundColor: colors.fg }} disabled={busy} onPress={onAccept} />
        </>
      ) : (
        <>
          {!standing && <T strong>{PARTICIPATION_STATUS_LABELS[me.status]}</T>}
          {me.status === "PENDING" && (
            <T muted>
              まだ参加は確定していません。ホストが承認すると確定し、通知でお知らせします。
              {me.guest_count > 0 && "残り枠が申し込んだ人数より少なくなると、申し込みは自動で取り消されます。"}
            </T>
          )}
          {me.status === "WAITLISTED" && <T muted>空きが出ると順番に通知でお知らせします。</T>}
        </>
      )}
      {(me.guest_count > 0 || canAskMore) && (
        <Row wrap>
          <T muted style={{ flex: 1, minWidth: 180 }}>
            {me.guest_count > 0
              ? `同行者 +${me.guest_count}人(来られなかった場合はあなたの無断欠席になります)`
              : "同行者なし"}
          </T>
          {open &&
            (reducing ? (
              <Row wrap>
                {guestChoices.map((n) => (
                  <Btn2
                    key={n}
                    small
                    title={n === 0 ? "なし" : `+${n}人`}
                    disabled={busy}
                    onPress={() => {
                      onReduceGuests(n);
                      setReducing(false);
                    }}
                  />
                ))}
                <Btn2 small title="やめる" onPress={() => setReducing(false)} />
              </Row>
            ) : (
              <TextBtn small title={canAskMore ? "人数を変更" : "人数を減らす"} onPress={() => setReducing(true)} />
            ))}
          {open && reducing && canAskMore && <T muted>増やす場合はホストの承認が必要です。承認されるまでは今の人数のままです。</T>}
        </Row>
      )}
      {me.requested_guest_count != null && (
        <Row wrap>
          <T style={{ flex: 1, minWidth: 180, color: "#ffb020" }}>同行者を+{me.requested_guest_count}人に増やす申請中(ホストの承認待ち)</T>
          {open && <TextBtn small title="申請を取り消す" disabled={busy} onPress={() => onReduceGuests(me.guest_count)} />}
        </Row>
      )}
      {others.length > 0 && <T muted>一緒に申し込み: {others.map((m) => m.user.nickname).join("、")}(キャンセルしても友達の参加はそのままです)</T>}
      {open &&
        (confirming ? (
          <Row wrap>
            <T style={{ flex: 1 }}>{me.status === "JOINED" ? "参加をキャンセルしますか?" : "申し込みを取り消しますか?"}</T>
            <Btn2 small danger title="はい" disabled={busy} onPress={onLeave} />
            <Btn2 small title="やめる" onPress={() => setConfirming(false)} />
          </Row>
        ) : (
          <TextBtn
            muted={me.status !== "JOINED"}
            danger={me.status === "JOINED"}
            style={{ alignSelf: seatedLook ? "center" : "flex-start" }}
            title={me.status === "JOINED" ? "参加をキャンセル" : me.offer_expires_at ? "今回は見送る" : "申し込みを取り消す"}
            onPress={() => setConfirming(true)}
          />
        ))}
    </Card>
  );
}

/** The top of a seated player's sheet: the game's photo, a big check, then when, where and check-in. */
function SeatedHero({ game, mapUrl }: { game: GameDetail; mapUrl?: string | null }) {
  const checkIn = checkInWindow(game.starts_at);
  const place = game.venue?.name ?? game.place_name;
  return (
    <>
      <View style={s.hero}>
        <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="fill" shade={false} style={StyleSheet.absoluteFill} />
        <LinearGradient colors={["rgba(8,26,18,0.55)", "rgba(11,13,17,0.92)"]} locations={[0, 0.85]} style={StyleSheet.absoluteFill} />
        <View style={s.ring2}>
          <View style={s.ring1}>
            <View style={s.check}>
              <Icon name="check" size={38} color={C.bg} strokeWidth={3} />
            </View>
          </View>
        </View>
        <T strong style={{ color: "#cfe8dc", fontSize: 13, marginTop: 6 }}>
          あなたの席は確保されています
        </T>
        <T style={{ fontSize: 28, fontWeight: "900", lineHeight: 36 }}>参加確定</T>
      </View>
      <Row gap={10} style={{ alignItems: "stretch" }}>
        <View style={[s.tile, { flex: 1 }]}>
          <TileLabel icon="calendar" label="日時" />
          <T style={s.value}>{formatDate(game.starts_at)}</T>
          <T muted small>
            {formatTimeRange(game.starts_at, game.ends_at)}
          </T>
        </View>
        <Pressable
          style={({ pressed }) => [s.tile, { flex: 1 }, pressed && mapUrl ? { opacity: 0.7 } : null]}
          disabled={!mapUrl}
          onPress={mapUrl ? () => Linking.openURL(mapUrl) : undefined}
        >
          <TileLabel icon="pin" label="会場" />
          <T style={[s.value, { fontSize: 14 }]} numberOfLines={2}>
            {place}
          </T>
          {mapUrl && <T small style={{ color: C.primaryStrong, fontWeight: "700" }}>地図を開く</T>}
        </Pressable>
      </Row>
      <Row gap={12} style={s.tile}>
        <View style={s.qr}>
          <Icon name="qr" size={20} color={C.success} />
        </View>
        <View style={{ flex: 1 }}>
          <T strong>
            チェックイン {formatTimeRange(new Date(checkIn.opens).toISOString(), new Date(checkIn.closes).toISOString())}
          </T>
          <T muted small>
            当日、会場で
          </T>
        </View>
      </Row>
    </>
  );
}

function TileLabel({ icon, label }: { icon: IconName; label: string }) {
  return (
    <Row gap={6} style={{ marginBottom: 2 }}>
      <Icon name={icon} size={15} color={C.success} />
      <T muted small strong>
        {label}
      </T>
    </Row>
  );
}

const s = StyleSheet.create({
  seatedPanel: { backgroundColor: "transparent", borderWidth: 0, padding: 0, gap: 10 },
  hero: { alignItems: "center", paddingTop: 24, paddingBottom: 22, paddingHorizontal: 16, borderRadius: 22, overflow: "hidden" },
  ring2: { width: 112, height: 112, borderRadius: 56, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(20,195,142,0.09)" },
  ring1: { width: 90, height: 90, borderRadius: 45, alignItems: "center", justifyContent: "center", backgroundColor: "rgba(20,195,142,0.22)" },
  check: { width: 72, height: 72, borderRadius: 36, alignItems: "center", justifyContent: "center", backgroundColor: C.success },
  tile: { gap: 2, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 16, backgroundColor: C.surface, borderWidth: 1, borderColor: C.line },
  value: { fontSize: 16, fontWeight: "800", lineHeight: 22 },
  qr: { width: 40, height: 40, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: C.successSoft },
});
