import { AppLogo } from "../ui/AppLogo";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { finishPractice, practiceAutoStart, practiceAutoStarted } from "../../tutorial";
import { Icon } from "../ui/Icon";
import { Sheet } from "../ui/Sheet";

/**
 * The practice game at the top of home for a new player, with a coach's note under it.
 * 参加 opens the same kind of confirmation as a real game, then the practice chat.
 * Right after signing up, that confirmation opens by itself the first time home shows.
 */
export function PracticeSpot({ onSkip }: { onSkip: () => void }) {
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(practiceAutoStart);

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
          <div className="featured-title">はじめての練習試合</div>
          <div className="featured-meta">
            <Icon name="calendar" size={13} /> いつでも <Icon name="pin" size={13} /> アプリ内
          </div>
          <div className="practice-foot">
            <span className="practice-host">
              <AppLogo size={20} />主催:SportMateコーチ
            </span>
            <button className="practice-join" onClick={() => setConfirming(true)}>
              参加
            </button>
          </div>
        </div>
      </div>
      <div className="practice-tip" role="note">
        <div className="practice-tip-kicker">チュートリアル</div>
        <div className="strong">まずは練習してみよう</div>
        <p className="muted small">本物そっくりの練習試合です。「参加」を押して、流れを体験してみましょう。</p>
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

      {confirming && (
        <Sheet title="はじめての練習試合" onClose={() => setConfirming(false)}>
          <div className="practice-sheet-kicker">参加の確認</div>
          <dl className="practice-facts">
            <dt>日時</dt>
            <dd>いつでも(練習用)</dd>
            <dt>場所</dt>
            <dd>アプリ内</dd>
            <dt>参加費</dt>
            <dd>無料</dd>
            <dt>持ち物</dt>
            <dd>やる気だけ 💪</dd>
          </dl>
          <div className="coach-note">
            <AppLogo size={28} />
            <p>本番では、ここで日時・場所・参加費を確認してから参加します。この練習では誰にも通知されません。</p>
          </div>
          <button className="btn" onClick={() => navigate("/practice")}>
            参加する
          </button>
        </Sheet>
      )}
    </section>
  );
}
