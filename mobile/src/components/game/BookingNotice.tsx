import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { markBooked } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import { bookingDeadline, formatDayTime } from "../../lib/time";
import type { GameDetail } from "../../types/api";
import { Alert, Btn2, Button, Card, Field, Input, Row, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

/**
 * A game posted as 人数が集まり次第予約 whose venue is not booked yet: everyone sees
 * that, and until when; the host marks it booked here.
 */
/** `actionOnly`: just the host's button and its sheet, for a card that already says what is waiting (GameProgress). */
export function BookingNotice({ game, isHost, actionOnly }: { game: GameDetail; isHost: boolean; actionOnly?: boolean }) {
  const [asking, setAsking] = useState(false);
  const [courtNo, setCourtNo] = useState(game.court_no ?? "");
  const queryClient = useQueryClient();
  const book = useMutation({
    mutationFn: () => markBooked(game.id, courtNo),
    onSuccess: (updated) => {
      queryClient.setQueryData(gameKey(game.id), updated);
      setAsking(false);
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });
  const deadline = formatDayTime(bookingDeadline(game.starts_at));
  const full = game.remaining === 0;

  const sheet = asking && (
        <Sheet title="会場の予約は完了しましたか?" onClose={() => setAsking(false)}>
          <T muted>参加者に「予約済み」と表示され、自動中止の対象から外れます。</T>
          <Field label="コート番号(任意)">
            <Input maxLength={20} value={courtNo} onChangeText={setCourtNo} />
          </Field>
          {book.isError && <Alert>更新できませんでした。画面を更新してもう一度お試しください。</Alert>}
          <Row>
            <Button title="予約完了にする" disabled={book.isPending} onPress={() => book.mutate()} style={{ flex: 1, alignSelf: "auto" }} />
            <Btn2 grow title="やめる" onPress={() => setAsking(false)} style={{ height: 54 }} />
          </Row>
        </Sheet>
      );
  if (actionOnly) {
    if (!isHost) return null;
    return (
      <>
        <T muted small>
          {full ? "定員が埋まりました。会場を予約してください。" : "人数が集まったら会場を予約してください。"}予約してもあなたの記録には影響しません。
        </T>
        <Btn2 primary title="予約完了にする" onPress={() => setAsking(true)} style={{ alignSelf: "flex-start" }} />
        {sheet}
      </>
    );
  }

  return (
    <Card tone="warn" title="会場はまだ予約されていません" gap={8}>
      {isHost ? (
        <T muted>
          {full ? "定員が埋まりました。会場を予約してください。" : "人数が集まったら会場を予約してください。"}
          {deadline}までに「予約完了」にしないと、試合は自動で中止になります(あなたの記録には残りません)。
        </T>
      ) : (
        <T muted>人数が集まり次第、ホストが予約します。{deadline}までに予約が完了しない場合、この試合は中止になりお知らせが届きます。</T>
      )}
      {isHost && <Button title="予約完了にする" onPress={() => setAsking(true)} style={{ alignSelf: "flex-start", paddingHorizontal: 20 }} />}
      {sheet}
    </Card>
  );
}
