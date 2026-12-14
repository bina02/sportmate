import { Link, useLocation, useParams } from "react-router";
import { ParticipationPanel } from "../components/ParticipationPanel";
import { SeatCount } from "../components/SeatCount";
import { useGameDetail } from "../hooks/useGameDetail";
import { BOOKING_STATUS_LABELS, CANCEL_REASON_MESSAGES, GAME_STATUS_LABELS, JOIN_POLICY_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import { formatGameTime } from "../time";

export function GameDetailPage() {
  const id = Number(useParams().id);
  const { data: game, isPending, isError } = useGameDetail(id);
  const created = (useLocation().state as { created?: boolean } | null)?.created;

  if (isError) return <p>試合が見つかりませんでした。</p>;
  if (isPending) return <p>読み込み中…</p>;

  const mapUrl = game.location
    ? `https://www.google.com/maps/search/?api=1&query=${game.location.lat},${game.location.lng}`
    : null;

  return (
    <section className="card">
      {created && <p className="notice">試合を作成しました。あなたは参加者1人目です。</p>}
      {game.status === "CANCELLED" && game.cancel_reason && (
        <p className="notice">{CANCEL_REASON_MESSAGES[game.cancel_reason]}</p>
      )}
      {game.blocked_user_joined && <p className="notice">ブロックしたユーザーが参加中です。</p>}
      <p className="muted">
        {game.sport.name} · <span className={`badge ${game.status.toLowerCase()}`}>{GAME_STATUS_LABELS[game.status]}</span>
      </p>
      <h2 className="title">{game.title}</h2>

      <div className="roster">
        <SeatCount game={game} />
        {game.min_players && <small>最少催行 {game.min_players}人</small>}
      </div>

      <dl className="facts">
        <dt>日時</dt>
        <dd>{formatGameTime(game.starts_at, game.ends_at)}</dd>
        <dt>場所</dt>
        <dd>
          {game.venue ? (
            <>
              {game.venue.name}
              {game.venue.address && <small>{game.venue.address}</small>}
              {game.venue.booking_url && (
                <a href={game.venue.booking_url} target="_blank" rel="noreferrer">
                  施設の予約ページ
                </a>
              )}
            </>
          ) : (
            <>
              {game.place_name}
              {mapUrl && (
                <a href={mapUrl} target="_blank" rel="noreferrer">
                  地図で見る
                </a>
              )}
            </>
          )}
        </dd>
        <dt>エリア</dt>
        <dd>{game.area ?? "未設定"}</dd>
        <dt>予約</dt>
        <dd>
          {BOOKING_STATUS_LABELS[game.booking_status]}
          {game.court_no && ` · コート ${game.court_no}`}
        </dd>
        <dt>レベル</dt>
        <dd>{SKILL_LEVEL_LABELS[game.skill_level]}</dd>
        <dt>参加方法</dt>
        <dd>{JOIN_POLICY_LABELS[game.join_policy]}</dd>
        {game.fee_note && (
          <>
            <dt>参加費</dt>
            <dd>{game.fee_note}</dd>
          </>
        )}
        <dt>ホスト</dt>
        <dd>{game.host.nickname}</dd>
      </dl>

      {game.notes && (
        <>
          <h3>持ち物・ルール</h3>
          <p className="notes">{game.notes}</p>
        </>
      )}

      <ParticipationPanel game={game} />

      <p>
        <Link to="/">← 試合一覧へ</Link>
      </p>
    </section>
  );
}
