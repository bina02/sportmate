import { useState } from "react";
import { Navigate, useNavigate } from "react-router";
import { Screen } from "../components/layout/Screen";
import { CoachNote, PracticeGameView, ownGame, useCoachGame } from "../components/practice/PracticeGameView";
import { Icon } from "../components/ui/Icon";
import { Sheet } from "../components/ui/Sheet";
import { useAuth } from "../hooks/useAuth";
import { practiceGame } from "../tutorial";

/** After step 1: the player's own practice game, laid out like a posted game. */
export function PracticeMinePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const saved = practiceGame();
  if (!saved) return <Navigate to="/practice/create" replace />;
  const game = ownGame(saved, user?.nickname ?? "あなた");

  const footer = (
    <button className="btn" onClick={() => navigate("/practice/join")}>
      次は参加してみる
    </button>
  );

  return (
    <Screen title="試合詳細" back="/" footer={footer}>
      <PracticeGameView
        game={game}
        mine
        top={
          <>
            <div className="card published">
              <div className="row published-head">
                <span className="published-icon">
                  <Icon name="check" size={18} />
                </span>
                <div className="grow">
                  <div className="card-title">試合を作りました(練習)</div>
                  <div className="muted small">本番ではここからLINEやXで共有して、参加者を集めます。</div>
                </div>
              </div>
            </div>
            <CoachNote>
              ステップ1クリア!あなたはこの試合のホストです。次は参加する側を体験しましょう。コーチの試合に参加してみてください。
            </CoachNote>
          </>
        }
      />
    </Screen>
  );
}

/** Step 2: the coach's game, joined through the same confirmation as a real game. */
export function PracticeJoinPage() {
  const navigate = useNavigate();
  const game = useCoachGame();
  const [joining, setJoining] = useState(false);

  const footer = (
    <button className="btn" onClick={() => setJoining(true)}>
      参加申し込み・残り{game.remaining}枠
    </button>
  );

  return (
    <Screen title="試合詳細" back="/" footer={footer}>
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
          <div className="card soft">
            <div className="card-title">自分の1枠</div>
            <p className="muted">申し込むとすぐに参加が確定します。</p>
          </div>
          <CoachNote>本番では、確定するとホストに通知が届き、試合のチャットに入れます。この練習では誰にも通知されません。</CoachNote>
          <button className="btn" onClick={() => navigate("/practice", { replace: true })}>
            参加する
          </button>
        </Sheet>
      )}
    </Screen>
  );
}
