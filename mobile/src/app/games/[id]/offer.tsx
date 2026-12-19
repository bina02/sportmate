import { router, useLocalSearchParams } from "expo-router";
import { useEffect, useState, type ReactNode } from "react";
import { StyleSheet, Text } from "react-native";
import { participationErrorMessage } from "../../../api/errors";
import { GameCard } from "../../../components/GameCard";
import { signedIn } from "../../../components/RequireAuth";
import { useGameDetail } from "../../../hooks/useGameDetail";
import { useParticipation } from "../../../hooks/useParticipation";
import { formatTime } from "../../../lib/time";
import { Alert, Btn2, Button, Empty, Loading, T } from "../../../ui/kit";
import { leave, Screen } from "../../../ui/Screen";
import { C } from "../../../ui/theme";

/** "mm:ss" left until `deadline`, ticking every second; null once it has passed. */
function useCountdown(deadline: string | null | undefined): string | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!deadline) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [deadline]);
  if (!deadline) return null;
  const left = Math.max(0, Math.floor((new Date(deadline).getTime() - now) / 1000));
  if (left === 0) return null;
  return `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
}

/** A freed seat held for a waiting player: accept it before the deadline or pass. */
export default signedIn(function SeatOfferScreen() {
  const id = Number(useLocalSearchParams<{ id: string }>().id);
  const toGame = () => leave(`/games/${id}`);
  const game = useGameDetail(id);
  const p = useParticipation(id);
  const me = p.roster.data?.me;
  const left = useCountdown(me?.offer_expires_at);
  const [passed, setPassed] = useState(false);

  if (!game.data || !p.roster.data) {
    return (
      <Screen title="空き枠のお知らせ" back={`/games/${id}`}>
        {game.isError ? <Empty>試合が見つかりませんでした。</Empty> : <Loading />}
      </Screen>
    );
  }

  let content: ReactNode;
  if (passed) {
    content = (
      <>
        <Text style={s.title}>今回は見送りました</Text>
        <T muted center>
          空き枠は次の方に案内されます。記録には残りません。
        </T>
        <Btn2 block title="ほかの試合を探す" onPress={() => router.replace("/")} />
      </>
    );
  } else if (me?.status === "JOINED") {
    content = (
      <>
        <Text style={s.title}>参加が確定しました</Text>
        <T muted center>
          試合のチャットで参加者と連絡が取れます。
        </T>
        <GameCard game={game.data} />
        <Button title="試合の詳細へ" onPress={toGame} />
      </>
    );
  } else if (me?.offer_expires_at && left) {
    content = (
      <>
        <Text style={s.title}>空きが出ました</Text>
        <T muted center>
          {me.waitlist_position ? `キャンセル待ち${me.waitlist_position}番` : "キャンセル待ち"}のあなたに先に案内しています
        </T>
        <Text style={s.countdown} accessibilityLiveRegion="polite" accessibilityLabel={`残り時間 ${left}`}>
          {left}
        </Text>
        <T muted center>
          {formatTime(me.offer_expires_at)}までに承諾してください。開始が近いほど承諾期限は短くなります。
        </T>
        <GameCard game={game.data} />
        {p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}
        <Button variant="warn" title="承諾して参加確定" disabled={p.busy} onPress={p.acceptOffer} />
        <Btn2 block title="今回は見送る" disabled={p.busy} onPress={() => p.leave(() => setPassed(true))} />
        <T muted center>
          承諾しないと次の人に回ります。見送っても記録は残りません。
        </T>
      </>
    );
  } else {
    content = (
      <>
        <Text style={s.title}>この空き枠の受付は終了しました</Text>
        <T muted center>
          {me?.status === "WAITLISTED" ? "期限を過ぎたため、次の方に案内されました。" : "この枠はすでに他の方に案内されています。"}
        </T>
        <GameCard game={game.data} />
        <Btn2 block title="試合の詳細へ" onPress={toGame} />
      </>
    );
  }

  return (
    <Screen title="空き枠のお知らせ" back={`/games/${id}`} bodyStyle={{ flexGrow: 1, justifyContent: "center" }}>
      {content}
    </Screen>
  );
});

const s = StyleSheet.create({
  title: { color: C.text, fontSize: 22, fontWeight: "700", textAlign: "center" },
  countdown: { color: C.warnStrong, fontSize: 48, fontWeight: "700", textAlign: "center", fontVariant: ["tabular-nums"] },
});
