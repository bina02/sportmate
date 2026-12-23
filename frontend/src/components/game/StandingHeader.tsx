import type { Standing, StandingKind } from "../../myStanding";
import { Icon, type IconName } from "../ui/Icon";

const ICONS: Record<StandingKind, IconName> = {
  answer: "bell",
  offer: "bell",
  joined: "check",
  pending: "hourglass",
  waitlisted: "queue",
};

/** The top of the viewer's own card: their state in big coloured letters. */
export function StandingHeader({ standing }: { standing: Standing }) {
  return (
    <div className="row standing-head">
      <span className="standing-icon">
        <Icon name={ICONS[standing.kind]} size={20} />
      </span>
      <span className="grow">
        <span className="muted small block">あなたの参加状況</span>
        <span className="standing-label block">{standing.label}</span>
      </span>
    </div>
  );
}
