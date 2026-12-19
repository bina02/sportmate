import { useState } from "react";
import { participationErrorMessage } from "../../api/errors";
import type { useParticipation } from "../../hooks/useParticipation";
import type { GameDetail } from "../../types/api";
import { Alert, Btn2, Button, Card, Row, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

type Props = {
  game: GameDetail;
  p: ReturnType<typeof useParticipation>;
  onClose: () => void;
};

/** Apply for a game: the player's own seat, plus one for each guest they bring. */
export function JoinSheet({ game, p, onClose }: Props) {
  // Applying to a game with a blocked user in it takes one extra confirmation.
  const [acknowledged, setAcknowledged] = useState(!game.blocked_user_joined);
  // Guests are friends without an account; the player answers for them.
  const maxGuests = game.max_group_size - 1;
  const [guests, setGuests] = useState(0);
  const seats = 1 + guests;
  // Free seats that are being kept for a group already in line are not there to take.
  const lineFirst = p.roster.data?.line_goes_first ?? false;
  const fits = game.remaining >= seats && !lineFirst;
  const approval = game.join_policy === "APPROVAL" || (guests > 0 && game.guests_need_approval);
  // Requests with guests that the host approves do not wait in line in a FREE game.
  const blocked = !fits && approval && game.join_policy === "FREE";
  const close = () => {
    p.resetJoin();
    onClose();
  };

  return (
    <Sheet title="参加を申し込む" onClose={close}>
      {maxGuests > 0 && (
        <Card tone="soft" title="同行者(アプリ未登録の友達)">
          <Row>
            <Btn2 small title="−" disabled={guests === 0} onPress={() => setGuests((n) => n - 1)} />
            <T strong center style={{ flex: 1 }}>
              {guests === 0 ? "なし" : `+${guests}人`}
            </T>
            <Btn2 small title="＋" disabled={guests >= maxGuests} onPress={() => setGuests((n) => n + 1)} />
          </Row>
          <T muted>
            1人につき{maxGuests}人まで。同行者の分も席が埋まります。同行者が来なかったときは、あなたの無断欠席として記録されます。
            {game.guests_need_approval && game.join_policy === "FREE" && "同行者つきの申し込みはホストの承認が必要です。"}
          </T>
        </Card>
      )}

      <Card tone="soft" title={guests === 0 ? "自分の1枠" : `${seats}枠(自分+同行者${guests}人)`}>
        <T muted>
          {blocked
            ? `残り${game.remaining}枠のため、この人数では申し込めません。同行者を減らしてください。`
            : lineFirst
              ? "空いている枠は、先にキャンセル待ちをしているグループのために確保されています。その次の順番で登録します。"
              : !fits
                ? guests === 0
                  ? "満員のため、キャンセル待ちの順番を1つ受け取ります。空きが出ると順番に案内します。"
                  : `残り${game.remaining}枠のため、キャンセル待ちに登録します。${seats}枠そろって空いたときに案内します。`
                : approval
                  ? "ホストが承認すると参加が確定します。"
                  : "申し込むとすぐに参加が確定します。"}
        </T>
      </Card>

      {p.error && <Alert>{participationErrorMessage(p.error)}</Alert>}

      {!acknowledged ? (
        <Card tone="warn" title="ブロックしたユーザーが参加しています">
          <T muted>それでも申し込みますか?</T>
          <Btn2 block title="確認して進む" onPress={() => setAcknowledged(true)} />
        </Card>
      ) : (
        <Button title={p.busy ? "申し込み中…" : joinLabel(fits, approval)} disabled={p.busy || blocked} onPress={() => p.join(guests, close)} />
      )}
    </Sheet>
  );
}

function joinLabel(fits: boolean, approval: boolean): string {
  if (!fits) return "キャンセル待ちに登録";
  return approval ? "参加を申し込む" : "参加する";
}
