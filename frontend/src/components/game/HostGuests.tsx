type Props = {
  /** Guests the host brings now. */
  guests: number;
  /** Seats nobody holds yet: the most the host can add. */
  seatsLeft: number;
  open: boolean;
  busy: boolean;
  onChange: (guests: number) => void;
};

/** The host's own guests: they take free seats at once, and can be dropped any time before the start. */
export function HostGuests({ guests, seatsLeft, open, busy, onChange }: Props) {
  return (
    <div className="card soft">
      <div className="card-title">あなたの同行者(アプリ未登録の友達)</div>
      <div className="row">
        <button
          className="btn2 small"
          aria-label="同行者を減らす"
          disabled={!open || busy || guests === 0}
          onClick={() => onChange(guests - 1)}
        >
          −
        </button>
        <span className="grow center strong" aria-live="polite">
          {guests === 0 ? "なし" : `+${guests}人`}
        </span>
        <button
          className="btn2 small"
          aria-label="同行者を増やす"
          disabled={!open || busy || seatsLeft <= 0}
          onClick={() => onChange(guests + 1)}
        >
          ＋
        </button>
      </div>
      <p className="muted">
        {seatsLeft > 0 ? `空いている席(残り${seatsLeft})にすぐ入ります。` : "空いている席がないため、これ以上は増やせません。"}
        減らした分の席はキャンセル待ちの人に回ります。
      </p>
    </div>
  );
}
