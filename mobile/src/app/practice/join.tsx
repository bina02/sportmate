import { router } from "expo-router";
import { useState } from "react";
import { CoachNote } from "../../components/practice/PracticeSpot";
import { PracticeGameView, useCoachGame } from "../../components/practice/PracticeGameView";
import { signedIn } from "../../components/RequireAuth";
import { Button, Card, T } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { Sheet } from "../../ui/Sheet";

/** Step 2: the coach's game, joined through the same confirmation as a real game. */
export default signedIn(function PracticeJoinScreen() {
  const game = useCoachGame();
  const [joining, setJoining] = useState(false);

  return (
    <Screen title="試合詳細" back="/" footer={<Button title={`参加申し込み・残り${game.remaining}枠`} onPress={() => setJoining(true)} />}>
      <PracticeGameView
        game={game}
        top={
          <CoachNote>
            ステップ2:気になる試合を見つけたら、日時・場所・参加費を確かめて「参加申し込み」を押します。押してみましょう👇
          </CoachNote>
        }
      />

      {joining && (
        <Sheet title="参加を申し込む" onClose={() => setJoining(false)}>
          <Card tone="soft" title="自分の1枠">
            <T muted>申し込むとすぐに参加が確定します。</T>
          </Card>
          <CoachNote>本番では、確定するとホストに通知が届き、試合のチャットに入れます。この練習では誰にも通知されません。</CoachNote>
          <Button
            title="参加する"
            onPress={() => {
              setJoining(false);
              router.replace("/practice");
            }}
          />
        </Sheet>
      )}
    </Screen>
  );
});
