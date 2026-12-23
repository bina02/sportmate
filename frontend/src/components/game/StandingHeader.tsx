import type { Standing, StandingKind } from "../../myStanding";
import { Icon, type IconName } from "../ui/Icon";

const ICONS: Record<StandingKind, IconName> = {
  answer: "bell",
  offer: "bell",
  joined: "check",
  pending: "hourglass",
  waitlisted: "queue",
};

/** The top of the viewer's own card: their state in big coloured letters, and the steps to a seat. */
export function StandingHeader({ standing }: { standing: Standing }) {
  return (
    <div className="standing-head">
      <div className="row">
        <span className="standing-icon">
          <Icon name={ICONS[standing.kind]} size={20} />
        </span>
        <span className="grow">
          <span className="muted small block">あなたの参加状況</span>
          <span className="standing-label block">{standing.label}</span>
        </span>
      </div>
      {standing.steps.length > 0 && (
        <ol className="standing-steps" aria-label="参加確定までの流れ">
          {standing.steps.map((s) => (
            <li key={s.label} className={s.state} aria-current={s.state === "now" ? "step" : undefined}>
              <span className="dot">{s.state === "done" && <Icon name="check" size={11} />}</span>
              {s.label}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
