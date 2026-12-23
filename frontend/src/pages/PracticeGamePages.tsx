import { useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router";
import { GameCard } from "../components/GameCard";
import { Screen } from "../components/layout/Screen";
import { CoachNote, PracticeGameView, ownGame, useCoachGames } from "../components/practice/PracticeGameView";
import { Icon } from "../components/ui/Icon";
import { Sheet } from "../components/ui/Sheet";
import { useAuth } from "../hooks/useAuth";
import { practiceGame, savePracticePick } from "../tutorial";

/** After step 1: the player's own practice game, laid out like a posted game. */
export function PracticeMinePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const saved = practiceGame();
  if (!saved) return <Navigate to="/practice/create" replace />;
  const game = ownGame(saved, user?.nickname ?? "あなた");

  const footer = (
    <button className="btn" onClick={() => navigate("/practice/pick")}>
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
              ステップ1クリア!あなたはこの試合のホストです。次は参加する側を体験しましょう。試合の一覧から、参加したい試合を探してみてください。
            </CoachNote>
          </>
        }
      />
    </Screen>
  );
}

/** Step 2a: pick a game from a list like さがす, the way a player finds a real one. */
export function PracticePickPage() {
  const games = useCoachGames();
  return (
    <Screen
      title={
        <span className="row">
          試合をさがす<span className="tag practice-badge">練習</span>
        </span>
      }
      back="/"
    >
      <CoachNote>
        ステップ2:参加したい試合を自分で選んでみましょう。日時・場所・レベル・残りの枠を見比べて、気になる試合をタップします👇
      </CoachNote>
      {games.map((g) => (
        <GameCard
          key={g.id}
          game={g}
          to={`/practice/join/${g.id}`}
          tags={
            <div className="row wrap">
              <span className="tag practice-badge">練習</span>
            </div>
          }
        />
      ))}
      <p className="muted small">本番では「さがす」タブで、種目・エリア・日程・近い順で絞り込めます。</p>
    </Screen>
  );
}

/** Step 2b: the picked game's page, joined through the same confirmation as a real game. */
export function PracticeJoinPage() {
  const navigate = useNavigate();
  const pick = Number(useParams().pick);
  const game = useCoachGames()[pick];
  const [joining, setJoining] = useState(false);
  if (!game) return <Navigate to="/practice/pick" replace />;

  const footer = (
    <button className="btn" onClick={() => setJoining(true)}>
      参加申し込み・残り{game.remaining}枠
    </button>
  );

  return (
    <Screen title="試合詳細" back="/practice/pick" footer={footer}>
      <PracticeGameView
        game={game}
        top={
          <CoachNote>
            日時・場所・参加費を確かめて、よければ「参加申し込み」を押します。ほかの試合を見るなら左上の戻るから👇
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
          <button
            className="btn"
            onClick={() => {
              savePracticePick(pick);
              navigate("/practice", { replace: true });
            }}
          >
            参加する
          </button>
        </Sheet>
      )}
    </Screen>
  );
}
