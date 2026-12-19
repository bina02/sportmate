import { useLocalSearchParams } from "expo-router";
import { useState, type ReactNode } from "react";
import { View } from "react-native";
import QRCode from "react-native-qrcode-svg";
import { attendanceErrorMessage } from "../../../api/errors";
import { codeFromScan, QrScanner } from "../../../components/game/QrScanner";
import { signedIn } from "../../../components/RequireAuth";
import { useAttendance } from "../../../hooks/useAttendance";
import { useAuth } from "../../../hooks/useAuth";
import { useGameDetail } from "../../../hooks/useGameDetail";
import { useParticipation } from "../../../hooks/useParticipation";
import { webUrl } from "../../../lib/config";
import { ATTENDANCE_LABELS, LEAVE_REASON_LABELS } from "../../../lib/labels";
import { formatTime, formatTimeRange } from "../../../lib/time";
import type { AttendanceSheet, GameDetail } from "../../../types/api";
import { Alert, Avatar, Btn2, Button, Card, Empty, List, ListRow, Loading, Row, SectionTitle, Stack, T, Tag, TextBtn } from "../../../ui/kit";
import { leave, Screen } from "../../../ui/Screen";
import { C, R } from "../../../ui/theme";

/**
 * Check-in for a seated player: by position, or by scanning the code another player
 * shows. The code is a link to this screen on the web, so any phone camera can scan it;
 * in the app the camera scanner reads it too.
 */
export default signedIn(function CheckInScreen() {
  const id = Number(useLocalSearchParams<{ id: string }>().id);
  const toGame = () => leave(`/games/${id}`);
  const { user } = useAuth();
  const game = useGameDetail(id);
  const roster = useParticipation(id).roster;
  const seated = roster.data?.me?.status === "JOINED";
  const a = useAttendance(id, seated, game.data?.ends_at);

  let content: ReactNode;
  if (game.isError) content = <Empty>試合が見つかりませんでした。</Empty>;
  else if (!game.data || !roster.data) content = <Loading />;
  else if (!seated || !user) {
    content = (
      <View style={{ alignItems: "center", gap: 12 }}>
        <Empty>チェックインできるのは、この試合に参加が確定している人だけです。</Empty>
        <Btn2 title="試合の詳細へ" onPress={toGame} />
      </View>
    );
  } else if (game.data.status === "CANCELLED") content = <Empty>この試合は中止になりました。</Empty>;
  else if (!a.sheet) content = <Loading />;
  else content = <CheckIn game={game.data} sheet={a.sheet} a={a} />;

  return (
    <Screen title="チェックイン" back={`/games/${id}`}>
      {content}
    </Screen>
  );
});

function CheckIn({ game, sheet, a }: { game: GameDetail; sheet: AttendanceSheet; a: ReturnType<typeof useAttendance> }) {
  const params = useLocalSearchParams<{ code?: string }>();
  const [scanned, setScanned] = useState<string | null>(params.code ? codeFromScan(params.code) : null);
  const [scanning, setScanning] = useState(false);
  const [showRoster, setShowRoster] = useState(false);
  const [leaving, setLeaving] = useState(false);

  const now = new Date();
  const opened = now >= new Date(sheet.check_in_opens_at);
  const open = opened && now <= new Date(sheet.check_in_closes_at);
  const started = now >= new Date(game.starts_at);
  const inProgress = started && now <= new Date(game.ends_at);
  const reviewOpen = started && now <= new Date(sheet.review_closes_at) && game.status !== "FINISHED";
  const absent = sheet.players.filter((p) => !p.checked_in && p.user.id !== sheet.me.user.id);
  const checkedIn = sheet.players.filter((p) => p.checked_in).length;
  // Guests have no account and cannot check in: the host says whether they came.
  const isHost = game.host.id === sheet.me.user.id;
  const withGuests = sheet.players.filter((p) => p.guest_count > 0);
  // The host says who left during the game and why: the reason decides the record.
  const mayHaveLeft = sheet.players.filter((p) => p.can_record_leave);
  const substitute = sheet.me.is_substitute;

  return (
    <>
      <View>
        <T strong>{game.title}</T>
        <T muted>
          {substitute
            ? `急募での参加・${formatTime(sheet.check_in_closes_at)}までにチェックイン`
            : `チェックイン可能時間 ${formatTimeRange(sheet.check_in_opens_at, sheet.check_in_closes_at)}`}
          ・{game.place_name}
        </T>
      </View>

      {a.error && <Alert>{attendanceErrorMessage(a.error)}</Alert>}

      {sheet.me.attendance ? (
        <Card tone="accent" title={`出席結果: ${ATTENDANCE_LABELS[sheet.me.attendance]}`} />
      ) : sheet.me.checked_in ? (
        <Card tone="accent" title="チェックイン済みです">
          {a.code && <T muted>位置情報が使えない参加者には、下のQRコードを見せてください。</T>}
        </Card>
      ) : !opened ? (
        <Card tone="soft" title={`チェックインは${formatTime(sheet.check_in_opens_at)}から始まります`}>
          <T muted>試合開始の30分前から、開始30分後まで受け付けます。会場に着いたらこの画面を開いてください。</T>
        </Card>
      ) : open ? (
        <>
          <Card tone="soft" title={substitute ? "参加が確定しました。会場に着いたらチェックイン" : "会場に着いたらチェックイン"}>
            <T muted>会場から一定の範囲内にいるかを位置情報で確認します。GPSの誤差の分だけ範囲を広げて判定します。</T>
          </Card>
          <Button title={a.busy ? "確認中…" : "位置情報でチェックイン"} disabled={a.busy} onPress={a.checkInByPosition} />
          {scanned ? (
            <Btn2 block title="読み取ったQRコードでチェックイン" disabled={a.busy} onPress={() => a.checkInByCode(scanned)} />
          ) : (
            <Card title="GPSがつかめませんか?">
              <T muted>チェックイン済みの他の参加者のQRコードを読み取ってください。友達や一緒に申し込んだ人のコードは使えません。</T>
              <Btn2 icon="qr" title="QRコードを読み取る" onPress={() => setScanning(true)} style={{ marginTop: 6 }} />
            </Card>
          )}
        </>
      ) : (
        <Card tone="soft" title="チェックインの受付は終了しました" />
      )}

      {sheet.me.checked_in && a.code && (
        <View style={{ alignItems: "center", gap: 8, padding: 16, borderWidth: 1, borderColor: C.line, borderRadius: R.card }}>
          <View style={{ padding: 12, backgroundColor: "#fff", borderRadius: 12 }}>
            <QRCode value={webUrl(`/games/${game.id}/check-in?code=${encodeURIComponent(a.code)}`)} size={184} />
          </View>
          <T muted>30秒ごとに更新されます</T>
        </View>
      )}

      <Row between>
        <T muted>
          チェックイン済み {checkedIn} / {sheet.players.length}人
        </T>
        <TextBtn title={showRoster ? "名簿を閉じる" : "名簿を見る"} onPress={() => setShowRoster((v) => !v)} />
      </Row>
      {showRoster && (
        <List>
          {sheet.players.map((p) => (
            <ListRow key={p.user.id}>
              <Avatar person={p.user} />
              <T style={{ flex: 1 }}>
                {p.user.nickname}
                {p.guest_count > 0 && <T muted>{` +${p.guest_count}`}</T>}
              </T>
              {p.is_substitute && <Tag tone="warn">急募</Tag>}
              {p.left_early ? <Tag tone="gray">途中離脱</Tag> : p.checked_in ? <Tag>チェックイン済み</Tag> : <Tag tone="gray">未</Tag>}
            </ListRow>
          ))}
        </List>
      )}

      {isHost && reviewOpen && withGuests.length > 0 && (
        <Stack>
          <SectionTitle>同行者の出席</SectionTitle>
          <T muted>
            同行者はチェックインできません。来なかったときは、連れてきた人の無断欠席として記録されます。
            {formatTime(sheet.review_closes_at)}まで変更できます。
          </T>
          {withGuests.map((p) => (
            <Card key={p.user.id} gap={10}>
              <Row>
                <Avatar person={p.user} />
                <T strong style={{ flex: 1 }}>
                  {p.user.nickname} +{p.guest_count}
                </T>
                {p.guests_no_show && <Tag tone="gray">来なかったと報告済み</Tag>}
              </Row>
              <Row>
                <Btn2 grow title="全員来た" disabled={a.busy || !p.guests_no_show} onPress={() => a.reportGuests(p.user.id, true)} />
                <Btn2 grow title="来なかった人がいる" disabled={a.busy || p.guests_no_show} onPress={() => a.reportGuests(p.user.id, false)} />
              </Row>
            </Card>
          ))}
        </Stack>
      )}

      {reviewOpen && mayHaveLeft.length > 0 && (
        <Stack>
          <SectionTitle>途中で帰った参加者</SectionTitle>
          <T muted>
            途中で帰った人がいたら、理由を選んでください。「ケガ・体調不良」は出席のまま、「個人の事情」は途中離脱として記録されます。
            {formatTime(sheet.review_closes_at)}まで変更できます。{inProgress && "欠員は試合の詳細画面から急募できます。"}
          </T>
          {mayHaveLeft.map((p) => (
            <Card key={p.user.id} gap={10}>
              <Row>
                <Avatar person={p.user} />
                <T strong style={{ flex: 1 }}>
                  {p.user.nickname}
                </T>
                {p.left_early && (
                  <Tag tone={p.leave_confirmed ? "gray" : "warn"}>
                    {p.leave_confirmed
                      ? `${LEAVE_REASON_LABELS[p.leave_reason ?? "PERSONAL"]}で記録`
                      : `本人の申告: ${LEAVE_REASON_LABELS[p.leave_reason ?? "PERSONAL"]}`}
                  </Tag>
                )}
              </Row>
              <Row>
                <Btn2
                  grow
                  title={LEAVE_REASON_LABELS.INJURY}
                  disabled={a.busy || (p.leave_confirmed && p.leave_reason === "INJURY")}
                  onPress={() => a.recordLeave(p.user.id, "INJURY")}
                />
                <Btn2
                  grow
                  title={LEAVE_REASON_LABELS.PERSONAL}
                  disabled={a.busy || (p.leave_confirmed && p.leave_reason === "PERSONAL")}
                  onPress={() => a.recordLeave(p.user.id, "PERSONAL")}
                />
              </Row>
              {p.left_early && (
                <TextBtn muted title="帰っていない(取り消す)" style={{ alignSelf: "flex-start" }} disabled={a.busy} onPress={() => a.recordLeave(p.user.id, null)} />
              )}
            </Card>
          ))}
        </Stack>
      )}

      {reviewOpen && absent.length > 0 && (
        <Stack>
          <SectionTitle>チェックインしていない参加者</SectionTitle>
          <T muted>
            来ていたかどうか教えてください。関係のない参加者2人以上が「来ていた」と答えると出席になります。受付は
            {formatTime(sheet.review_closes_at)}までです。
          </T>
          {absent.map((p) => (
            <Card key={p.user.id} gap={10}>
              <Row>
                <Avatar person={p.user} />
                <T strong style={{ flex: 1 }}>
                  {p.user.nickname}
                </T>
                {p.my_answer !== null && <Tag tone="gray">{p.my_answer ? "来ていたと回答" : "来ていなかったと回答"}</Tag>}
              </Row>
              {p.can_answer && (
                <Row>
                  <Btn2 grow title="来ていた" disabled={a.busy} onPress={() => a.answer(p.user.id, true)} />
                  <Btn2 grow title="来ていなかった" disabled={a.busy} onPress={() => a.answer(p.user.id, false)} />
                </Row>
              )}
            </Card>
          ))}
        </Stack>
      )}

      {sheet.me.checked_in && inProgress && !sheet.me.left_early && (
        <View style={{ paddingTop: 8 }}>
          {leaving ? (
            <Card tone="warn" title="途中で帰る理由" gap={10}>
              <T muted>
                ホストに通知されます。ホストがケガ・体調不良と確認した場合は出席のまま、それ以外は「途中離脱」として記録され、出席率に反映されます。
              </T>
              <Row>
                <Btn2 grow title={LEAVE_REASON_LABELS.INJURY} disabled={a.busy} onPress={() => a.leaveEarly("INJURY")} />
                <Btn2 grow title={LEAVE_REASON_LABELS.PERSONAL} disabled={a.busy} onPress={() => a.leaveEarly("PERSONAL")} />
              </Row>
              <TextBtn muted title="やめる" style={{ alignSelf: "flex-start" }} onPress={() => setLeaving(false)} />
            </Card>
          ) : (
            <Btn2 block danger title="試合中に途中離脱(ケガ・体調不良・個人の事情)" onPress={() => setLeaving(true)} />
          )}
        </View>
      )}
      {sheet.me.left_early && !sheet.me.attendance && (
        <T muted center>
          {sheet.me.leave_confirmed && sheet.me.leave_reason === "INJURY"
            ? "ホストがケガ・体調不良による途中離脱と確認しました。出席として記録されます。"
            : "途中離脱を記録し、ホストに伝えました。"}
        </T>
      )}
      {scanning && (
        <QrScanner
          onClose={() => setScanning(false)}
          onCode={(code) => {
            setScanning(false);
            setScanned(code);
            a.checkInByCode(code);
          }}
        />
      )}
    </>
  );
}
