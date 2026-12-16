import { Link } from "react-router";

/**
 * 自己紹介: the player's bio in its own card, shown the same way on マイページ and on
 * other players' profiles. On your own page an empty bio becomes a prompt to write one.
 */
export function BioSection({ bio, editable = false }: { bio: string | null; editable?: boolean }) {
  const text = bio?.trim();
  return (
    <section className="bio-section">
      <div className="section-head">
        <h2 className="section-title">自己紹介</h2>
        {editable && text && (
          <Link to="/profile/edit" className="text-btn small">
            編集
          </Link>
        )}
      </div>
      {text ? (
        <div className="card bio-card">
          <p className="pre bio-text">{text}</p>
        </div>
      ) : editable ? (
        <Link to="/profile/edit" className="bio-empty">
          <span className="strong">自己紹介を書いてみよう</span>
          <span className="muted">好きな種目やプレースタイル、参加しやすい曜日などを書くと、一緒にプレーする人が安心できます。</span>
          <span className="text-btn small">＋ 自己紹介を書く</span>
        </Link>
      ) : (
        <div className="card bio-card">
          <p className="muted bio-text">まだ自己紹介はありません。</p>
        </div>
      )}
    </section>
  );
}
