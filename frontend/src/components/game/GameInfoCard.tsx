import type { ReactNode } from "react";
import { Link } from "react-router";
import { cancelRisks, type StatusTone, type ViewerStatus } from "../../gameStatus";
import { formatGameTime } from "../../time";
import type { GameDetail, GameSummary } from "../../types/api";
import { seatSummary } from "../GameCard";
import { Icon, type IconName } from "../ui/Icon";

const STATUS_ICONS: Record<StatusTone, IconName> = {
  answer: "bell",
  offer: "bell",
  joined: "check",
  pending: "hourglass",
  waitlisted: "queue",
  info: "users",
  closed: "calendar",
};

type Props = {
  game: GameSummary & Pick<GameDetail, "fee_note" | "min_players">;
  /** Where the viewer stands, across the top of the card. */
  status: ViewerStatus | null;
  onStatus?: () => void;
  mapUrl?: string | null;
  onMembers?: () => void;
  /** Added after the seats left, such as how many wait for approval. */
  seatsNote?: string;
  host: string;
  hostTo?: string;
  onDetails?: () => void;
  detailsNote?: string;
};

/** A game on one card, short enough to read without scrolling: the viewer's status, then one fact a row. */
export function GameInfoCard({ game, status, onStatus, mapUrl, onMembers, seatsNote, host, hostTo, onDetails, detailsNote }: Props) {
  const left = game.remaining === 0 ? "満員" : seatSummary(game).left;
  const area = game.area && game.area !== game.place_name ? game.area : undefined;
  return (
    <section className="card game-info">
      {status && <StatusStrip status={status} onClick={onStatus} />}
      <div className="fact-rows">
        <FactRow icon="calendar" title={formatGameTime(game.starts_at, game.ends_at)} />
        <FactRow icon="pin" title={game.place_name} sub={area} href={mapUrl ?? undefined} end={mapUrl ? "地図" : undefined} />
        <FactRow
          icon="users"
          title={`${game.current_count} / ${game.capacity}人`}
          sub={[left, seatsNote].filter(Boolean).join("・") || undefined}
          onClick={onMembers}
          end={onMembers ? "一覧" : undefined}
        />
        <FactRow icon="yen" title={game.fee_note ?? "参加費の記載なし"} />
        {cancelRisks(game).map((r) => (
          <FactRow key={r.kind} warn icon={r.kind === "booking" ? "building" : "hourglass"} title={r.title} sub={r.sub} />
        ))}
        <FactRow icon="star" title={host} sub="ホスト" to={hostTo} />
        {onDetails && <FactRow icon="info" title="くわしい情報" sub={detailsNote} onClick={onDetails} />}
      </div>
    </section>
  );
}

function StatusStrip({ status, onClick }: { status: ViewerStatus; onClick?: () => void }) {
  const cls = `status-strip st-${status.tone}`;
  const body = (
    <>
      <span className="status-dot">
        <Icon name={STATUS_ICONS[status.tone]} size={16} />
      </span>
      <span className="grow">
        <span className="status-title block">{status.title}</span>
        {status.sub && <span className="muted small block">{status.sub}</span>}
      </span>
      {onClick && <Icon name="forward" size={16} />}
    </>
  );
  return onClick ? (
    <button className={cls} onClick={onClick}>
      {body}
    </button>
  ) : (
    <div className={cls}>{body}</div>
  );
}

type RowProps = {
  icon: IconName;
  title: string;
  sub?: string;
  warn?: boolean;
  /** Words at the right end; without them a row that leads somewhere gets an arrow. */
  end?: ReactNode;
  to?: string;
  href?: string;
  onClick?: () => void;
};

function FactRow({ icon, title, sub, warn, end, to, href, onClick }: RowProps) {
  const cls = warn ? "fact-row warn" : "fact-row";
  const body = (
    <>
      <Icon name={icon} size={19} />
      <span className="grow">
        <span className="strong block">{title}</span>
        {sub && <span className="muted small block">{sub}</span>}
      </span>
      {end ? <span className="fact-end">{end}</span> : (to || href || onClick) && <Icon name="forward" size={16} />}
    </>
  );
  if (to) return <Link to={to} className={cls}>{body}</Link>;
  if (href) return <a href={href} target="_blank" rel="noreferrer" className={cls}>{body}</a>;
  if (onClick) return <button className={cls} onClick={onClick}>{body}</button>;
  return <div className={cls}>{body}</div>;
}
