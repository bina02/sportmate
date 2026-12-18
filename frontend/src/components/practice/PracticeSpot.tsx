import { AppLogo } from "../ui/AppLogo";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { finishPractice, practiceAutoStart, practiceAutoStarted, practiceGame } from "../../tutorial";
import { Icon } from "../ui/Icon";
import { Sheet } from "../ui/Sheet";

const STEPS = ["試合を作ってみる", "コーチの試合に参加する", "チャットであいさつ"];

/**
 * The practice at the top of home for a new player, with a coach's note under it:
 * post a game, then join the coach's game and say hello in its chat.
 * Right after signing up, its explanation opens by itself the first time home shows.
 */
export function PracticeSpot({ onSkip }: { onSkip: () => void }) {
  const navigate = useNavigate();
  const [explaining, setExplaining] = useState(practiceAutoStart);
  // Step 1 done: carry on from joining.
  const created = practiceGame() !== null;
  const start = () => navigate(created ? "/practice/join" : "/practice/create");

  // Only the first visit to home opens it; closing it leaves the card to tap later.
  useEffect(() => {
    practiceAutoStarted();
  }, []);

  return (
    <section className="practice-spot">
      <div className="practice-card">
        <span className="practice-kicker">PRACTICE</span>
        <span className="practice-target" aria-hidden="true">
          🎯
        </span>
        <div className="practice-text">
          <span className="tag practice-tag">チュートリアル</span>
          <div className="featured-title">作って、参加してみよう</div>
          <ol className="practice-steps">
            {STEPS.map((s, i) => (
              <li key={s} className={i === 0 && created ? "done" : undefined}>
                <span className="practice-step-no">{i === 0 && created ? <Icon name="check" size={12} /> : i + 1}</span>
                {s}
              </li>
            ))}
          </ol>
          <div className="practice-foot">
            <span className="practice-host">
              <AppLogo size={20} />
              コーチ:SportMate
            </span>
            <button className="practice-join" onClick={start}>
              {created ? "つづける" : "はじめる"}
            </button>
          </div>
        </div>
      </div>
      <div className="practice-tip" role="note">
        <div className="practice-tip-kicker">チュートリアル</div>
        <div className="strong">{created ? "次はコーチの試合に参加しよう" : "まずは練習してみよう"}</div>
        <p className="muted small">本番と同じ画面で、試合を作って参加するまでを体験できます。誰にも公開・通知されません。</p>
        <button
          className="text-btn muted small self-end"
          onClick={() => {
            finishPractice();
            onSkip();
          }}
        >
          スキップ
        </button>
      </div>

      {explaining && (
        <Sheet title="はじめての練習" onClose={() => setExplaining(false)}>
          <div className="practice-sheet-kicker">3ステップ・約1分</div>
          <ol className="practice-plan">
            {STEPS.map((s, i) => (
              <li key={s}>
                <span className="practice-step-no">{i + 1}</span>
                {s}
              </li>
            ))}
          </ol>
          <div className="coach-note">
            <AppLogo size={28} />
            <p>SportMateでは、試合を作る人(ホスト)と参加する人がいます。両方を練習用の試合で体験してみましょう。</p>
          </div>
          <button className="btn" onClick={start}>
            はじめる
          </button>
        </Sheet>
      )}
    </section>
  );
}
