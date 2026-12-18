import type { ReactNode } from "react";
import { Icon, type IconName } from "../ui/Icon";

/** One fact about a game on its page: an icon, a line and an optional second line. */
export function InfoRow({ icon, title, sub, action }: { icon: IconName; title: string; sub?: string; action?: ReactNode }) {
  return (
    <div className="info-row">
      <span className="info-icon">
        <Icon name={icon} size={18} />
      </span>
      <div className="grow">
        <div className="strong">{title}</div>
        {sub && <div className="muted small">{sub}</div>}
      </div>
      {action}
    </div>
  );
}
