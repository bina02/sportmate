import { usePathname } from "expo-router";
import { useState, type ReactNode } from "react";
import { urgentCallErrorMessage } from "../../api/errors";
import { useAuth } from "../../hooks/useAuth";
import { useUrgentCall } from "../../hooks/useUrgentCall";
import { go } from "../../lib/nav";
import { formatTime } from "../../lib/time";
import { usePhoneGate } from "../../phone/PhoneVerification";
import type { GameDetail } from "../../types/api";
import { Alert, Btn2, Button, Card, Row, T, Tag } from "../../ui/kit";
import { C } from "../../ui/theme";

/**
 * 急募: while a game is being played, the host calls for substitutes for the players
 * who did not come or had to leave, and anyone who can get there takes the seat.
 * Renders nothing outside the game's hours.
 */
export function UrgentCall({ game, isHost, seated }: { game: GameDetail; isHost: boolean; seated: boolean }) {
  const { user } = useAuth();
  const u = useUrgentCall(game);
  const state = u.state;
  if (!state) return null;
  const error = u.error ? <Alert>{urgentCallErrorMessage(u.error)}</Alert> : null;

  if (isHost) return <HostCall game={game} u={u} error={error} />;
  if (!state.is_open) return error;
  // Players already in the game only see that the host is looking for someone.
  if (seated) return <Alert tone="info">ホストが急募中です(あと{state.seats_left}人)。</Alert>;
  return <Invitation game={game} u={u} signedIn={!!user} error={error} />;
}

type Call = ReturnType<typeof useUrgentCall>;

function HostCall({ game, u, error }: { game: GameDetail; u: Call; error: ReactNode }) {
  const state = u.state!;
  const most = Math.min(state.vacancies, 5);
  const [seats, setSeats] = useState(1);
  const wanted = Math.min(seats, Math.max(most, 1));

  if (state.is_open && state.call) {
    return (
      <Card tone="warn" gap={10}>
        <Row between>
          <T strong style={{ color: C.warn }}>
            急募中
          </T>
          <Tag tone="warn">
            {state.call.filled} / {state.call.seats}人 決定
          </Tag>
        </Row>
        <T muted>
          キャンセル待ちの方と、近くのプレイヤー（{game.sport.name}をする人を優先）に通知し、「さがす」にも載せました。先着順で決まり、{formatTime(state.call.closes_at)}
          に締め切ります。来た人は会場でチェックインします。
        </T>
        {error}
        <Btn2 block title="急募を締め切る" disabled={u.busy} onPress={u.close} />
      </Card>
    );
  }
  if (!state.can_open) {
    // Someone accepted and is on the way, or there is nothing to fill.
    if (state.call?.status === "FILLED" && state.vacancies === 0) {
      return <Alert tone="success">急募で{state.call.filled}人が決まりました。会場に着いたらチェックインしてもらってください。</Alert>;
    }
    if (state.vacancies > 0 && state.calls_left === 0) return <Alert tone="info">この試合の急募は3回までです。</Alert>;
    return error;
  }
  return (
    <Card tone="warn" title={`欠員が${state.vacancies}人います`} gap={10}>
      <T muted>
        来ていない人・途中で帰った人の代わりを、今から募集できます。キャンセル待ちの方と近くのプレイヤー（{game.sport.name}
        をする人を優先）に通知が届き、「さがす」にも載ります。先着順で決まります。
      </T>
      {most > 1 && (
        <Row>
          <Btn2 small title="−" disabled={wanted <= 1} onPress={() => setSeats(wanted - 1)} />
          <T strong center style={{ flex: 1 }}>
            {wanted}人
          </T>
          <Btn2 small title="＋" disabled={wanted >= most} onPress={() => setSeats(wanted + 1)} />
        </Row>
      )}
      {error}
      <Button title={`${wanted}人を急募する`} disabled={u.busy} onPress={() => u.open(wanted)} />
    </Card>
  );
}

function Invitation({ game, u, signedIn, error }: { game: GameDetail; u: Call; signedIn: boolean; error: ReactNode }) {
  const state = u.state!;
  const pathname = usePathname();
  const { requireVerifiedPhone } = usePhoneGate();
  return (
    <Card tone="warn" gap={10}>
      <Row between>
        <T strong style={{ color: C.warn }}>
          急募中・今すぐ参加できます
        </T>
        <Tag tone="warn">あと{state.seats_left}人</Tag>
      </Row>
      <T muted>
        開催中の試合に欠員が出ました。試合は{formatTime(game.ends_at)}まで。先着順で参加が確定し、会場に着いたらチェックインします。
        参加を決めて来なかった場合は無断欠席になります。
      </T>
      {error}
      {signedIn ? (
        <Button
          title={state.can_accept ? "今すぐ参加する" : "この試合には参加できません"}
          disabled={u.busy || !state.can_accept}
          onPress={() => requireVerifiedPhone(() => u.accept(() => go(`/games/${game.id}/check-in`)))}
        />
      ) : (
        <Button title="ログインして参加する" onPress={() => go(`/login?from=${encodeURIComponent(pathname)}`)} />
      )}
    </Card>
  );
}
