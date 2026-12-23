import { useState } from "react";
import { participationErrorMessage } from "../api/errors";
import { Link, Navigate, useLocation, useParams } from "react-router";
import { GameTags, SeatBar, seatSummary } from "../components/GameCard";
import { SportCover } from "../components/ui/SportCover";
import { GameProgress } from "../components/game/GameProgress";
import { Sheet } from "../components/ui/Sheet";
import { gameProgress } from "../gameProgress";
import { BookingNotice } from "../components/game/BookingNotice";
import { CancelGame } from "../components/game/CancelGame";
import { EditGame } from "../components/game/EditGame";
import { CoverEditor } from "../components/game/CoverEditor";
import { HostRequests } from "../components/game/HostRequests";
import { JoinSheet } from "../components/game/JoinSheet";
import { VenueMap } from "../components/place/PlacePicker";
import { LineMark } from "../components/ui/LineMark";
import { XMark } from "../components/ui/XMark";
import { HostGuests } from "../components/game/HostGuests";
import { MyStatus } from "../components/game/MyStatus";
import { RemovePlayer } from "../components/game/RemovePlayer";
import { UrgentCall } from "../components/game/UrgentCall";
import { HostTransferPanel } from "../components/HostTransferPanel";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { InfoRow } from "../components/game/InfoRow";
import { useAuth } from "../hooks/useAuth";
import { useGameDetail } from "../hooks/useGameDetail";
import { useParticipation } from "../hooks/useParticipation";
import { BOOKING_STATUS_LABELS, CANCEL_REASON_MESSAGES, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../labels";
import { standingOf } from "../myStanding";
import { usePhoneGate } from "../phone/PhoneVerification";
import { checkInWindow, formatDate, formatGameTime, formatTimeRange } from "../time";
import type { GameDetail } from "../types/api";

export function GameDetailPage() {
  const id = Number(useParams().id);
  const { data: game, isPending, isError } = useGameDetail(id);
  // Check-in codes used to link here; they belong to the check-in screen now.
  const code = new URLSearchParams(useLocation().search).get("code");
  if (code) return <Navigate to={`/games/${id}/check-in?code=${encodeURIComponent(code)}`} replace />;

  // An address that is not a game number (/games/abc) is never fetched.
  if (isError || !Number.isInteger(id)) {
    return (
      <Screen title="試合詳細" back>
        <p className="empty">試合が見つかりませんでした。</p>
      </Screen>
    );
  }
  if (isPending) {
    return (
      <Screen title="試合詳細" back>
        <Loading />
      </Screen>
    );
  }
  return <GameDetailView game={game} />;
}

function GameDetailView({ game }: { game: GameDetail }) {
  const { user } = useAuth();
  const location = useLocation();
  const { created, coverFailed } = (location.state as { created?: boolean; coverFailed?: boolean } | null) ?? {};
  const p = useParticipation(game.id);
  const [joining, setJoining] = useState(false);
  const { requireVerifiedPhone } = usePhoneGate();
  const [showMembers, setShowMembers] = useState(false);
  const [managing, setManaging] = useState(false);

  const roster = p.roster.data;
  const isHost = user?.id === game.host.id;
  const open = (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at) > new Date();
  const me = roster?.me ?? null;
  // A friend who was brought along is not in yet: no chat or check-in until they say yes.
  const seated = (me?.status === "JOINED" && !me.confirm_by) || isHost;
  const seats = seatSummary(game);
  const coords = game.venue?.lat && game.venue.lng ? game.venue : game.location;
  const mapUrl = coords ? `https://www.google.com/maps/search/?api=1&query=${coords.lat},${coords.lng}` : null;

  // Simply seated: the details of the seat move into the 参加管理 sheet.
  const settled =
    !!me && !!user && !isHost && game.status !== "CANCELLED" && me.status === "JOINED" && !me.confirm_by && !me.offer_expires_at;
  const progress = gameProgress(game, seated, me && standingOf(me));

  let footer = null;
  if (seated && game.status !== "CANCELLED") {
    footer = (
      <div className="row">
        {settled && open && (
          <button className="btn2 footer-side" onClick={() => setManaging(true)}>
            参加管理
          </button>
        )}
        <Link to={`/games/${game.id}/chat`} className="btn grow">
          <Icon name="chat" size={18} />
          チャットを開く
        </Link>
      </div>
    );
  } else if (!user && open) {
    footer = (
      <Link to="/login" state={{ from: location.pathname }} className="btn">
        ログインして参加する
      </Link>
    );
  } else if (user && !me && open && roster) {
    footer = (
      <button className="btn" onClick={() => requireVerifiedPhone(() => setJoining(true))}>
        {game.remaining === 0 || roster.line_goes_first ? "キャンセル待ちに登録" : `参加申し込み・残り${game.remaining}枠`}
      </button>
    );
  }

  return (
    <Screen
      title="試合詳細"
      back
      footer={footer}
    >
      {coverFailed && !game.cover_url && (
        <p className="alert error">カバー写真をアップロードできませんでした。写真右上の「カバーを変更」からもう一度お試しください。</p>
      )}
      {game.status === "CANCELLED" && game.cancel_reason && (
        <div className="card danger">
          <div className="card-title">この試合は中止になりました</div>
          <p className="muted">{CANCEL_REASON_MESSAGES[game.cancel_reason]}</p>
          {game.cancel_note && <p className="cancel-note">「{game.cancel_note}」</p>}
        </div>
      )}
      {game.blocked_user_joined && <p className="alert error">ブロックしたユーザーが参加中です。</p>}

      <SportCover sport={game.sport} photo={game.cover_url} variant="hero">
        {isHost && (game.status === "OPEN" || game.status === "CONFIRMED") && <CoverEditor game={game} />}
        <div className="hero-text">
          <GameTags game={game} />
          <h2 className="hero-title">{game.title}</h2>
          {game.tagline && <p className="hero-tagline">{game.tagline}</p>}
        </div>
      </SportCover>

      {created && <PublishedCard game={game} />}

      <div className="fact-chips">
        <div className="card fact-chip">
          <Icon name="calendar" size={16} />
          <span className="strong">{formatDate(game.starts_at)}</span>
          <span className="muted small">{formatTimeRange(game.starts_at, game.ends_at)}</span>
        </div>
        <a className="card fact-chip" href={mapUrl ?? undefined} target="_blank" rel="noreferrer">
          <Icon name="pin" size={16} />
          <span className="strong clamp1">{game.area ?? game.place_name}</span>
          <span className="muted small clamp1">{game.venue?.name ?? game.place_name}</span>
        </a>
        <div className="card fact-chip">
          <Icon name="users" size={16} />
          <span className="strong">
            {game.current_count} / {game.capacity}人
          </span>
          {seats.left ? <span className={seats.full ? "muted small seats full" : "muted small"}>{seats.left}</span> : <SeatBar game={game} />}
        </div>
      </div>

      {progress ? (
        <GameProgress progress={progress}>
          {game.booking_status === "PENDING" && <BookingNotice game={game} isHost={isHost} actionOnly />}
        </GameProgress>
      ) : (
        game.booking_status === "PENDING" &&
        (game.status === "OPEN" || game.status === "CONFIRMED") && <BookingNotice game={game} isHost={isHost} />
      )}


      {roster && <UrgentCall game={game} isHost={isHost} seated={seated} />}
      {me?.status === "JOINED" && !me.confirm_by && game.status !== "CANCELLED" && (
        <CheckInEntry game={game} substitute={me.is_substitute} />
      )}
      {settled && me && (
        <button className="card my-seat" onClick={() => setManaging(true)}>
          <span className="my-seat-check">
            <Icon name="check" size={13} />
          </span>
          <span className="grow">
            <span className="strong block">
              参加確定・あなた{me.guest_count > 0 ? `＋同行者${me.guest_count}人` : ""}
            </span>
            <span className="muted small block">
              {me.requested_guest_count != null
                ? `同行者を+${me.requested_guest_count}人に増やす申請中(ホストの承認待ち)`
                : me.guest_count > 0
                  ? "来られない同行者はあなたの無断欠席になります"
                  : "キャンセルや同行者の変更は「参加管理」から"}
            </span>
          </span>
          <Icon name="forward" size={16} />
        </button>
      )}
      {managing && me && (
        <Sheet title="参加管理" onClose={() => setManaging(false)}>
          <MyStatus
            me={me}
            group={roster?.my_group ?? []}
            open={open}
            busy={p.busy}
            onLeave={() => p.leave(() => setManaging(false))}
            onAccept={p.acceptOffer}
            onConfirm={() => requireVerifiedPhone(p.confirm)}
            onReduceGuests={(n) => p.reduceGuests(n)}
            maxGuests={game.max_group_size - 1}
          />
          {p.error && <p className="alert error">{participationErrorMessage(p.error)}</p>}
        </Sheet>
      )}
      {!settled && me && user && !isHost && game.status !== "CANCELLED" && (
        <MyStatus
          me={me}
          group={roster?.my_group ?? []}
          open={open}
          busy={p.busy}
          onLeave={() => p.leave()}
          onAccept={p.acceptOffer}
          onConfirm={() => requireVerifiedPhone(p.confirm)}
          onReduceGuests={(n) => p.reduceGuests(n)}
          maxGuests={game.max_group_size - 1}
        />
      )}
      {isHost && game.status !== "CANCELLED" && <p className="alert info">あなたはこの試合のホストです。</p>}
      {isHost && open && <EditGame game={game} />}
      {isHost && roster && game.status !== "CANCELLED" && (
        <HostGuests
          guests={me?.guest_count ?? 0}
          seatsLeft={game.capacity - game.current_count}
          open={open}
          busy={p.busy}
          onChange={(n) => p.setGuests(n)}
        />
      )}
      <Link to={`/users/${game.host.id}`} className={user ? "card host-card" : "card host-card disabled"} onClick={(e) => !user && e.preventDefault()}>
        <Avatar person={game.host} />
        <span className="grow">
          <span className="strong block">
            {game.host.nickname} <span className="muted small">ホスト</span>
          </span>
          <span className="muted small block">出席率とノーショー記録はプロフィールで確認できます</span>
        </span>
        {user && <Icon name="forward" size={16} />}
      </Link>

      {!joining && !managing && p.error && <p className="alert error">{participationErrorMessage(p.error)}</p>}

      <div className="card info-rows">
        <InfoRow
          icon="pin"
          title={game.venue?.name ?? game.place_name}
          sub={[game.area, game.venue?.address].filter(Boolean).join("・") || undefined}
          action={mapUrl ? <a href={mapUrl} target="_blank" rel="noreferrer" className="text-btn small">地図</a> : undefined}
        />
        <InfoRow icon="yen" title={game.fee_note ?? "参加費の記載なし"} />
        <InfoRow icon="star" title={GAME_LEVEL_LABELS[game.skill_level]} />
        <InfoRow
          icon="users"
          title={JOIN_POLICY_LABELS[game.join_policy]}
          sub={
            game.max_group_size > 1
              ? `同行者(未登録の友達)は1人につき${game.max_group_size - 1}人まで${game.guests_need_approval && game.join_policy === "FREE" ? "・同行者つきは承認制" : ""}`
              : "同行者なし・1人ずつの申し込みのみ"
          }
        />
      </div>
      {coords && <VenueMap at={{ lat: Number(coords.lat), lng: Number(coords.lng) }} name={game.venue?.name ?? game.place_name} />}

      <dl className="card facts">
        {game.min_players && (
          <div>
            <dt>最少人数</dt>
            <dd>{game.min_players}人(24時間前に判定)</dd>
          </div>
        )}
        <div>
          <dt>会場予約</dt>
          <dd>
            {game.booking_status === "PENDING" ? `未予約(${BOOKING_STATUS_LABELS.PENDING})` : BOOKING_STATUS_LABELS[game.booking_status]}
            {game.court_no && `・コート ${game.court_no}`}
            {game.venue?.booking_url && (
              <a href={game.venue.booking_url} target="_blank" rel="noreferrer">
                施設の予約ページ
              </a>
            )}
          </dd>
        </div>
      </dl>

      {game.notes && (
        <div className="card">
          <div className="card-title">持ち物・ルール</div>
          <p className="pre">{game.notes}</p>
        </div>
      )}

      {roster && (
        <section className="stack">
          <button className="row plain-button" onClick={() => setShowMembers((v) => !v)} aria-expanded={showMembers}>
            <span className="avatar-stack">
              {roster.joined.slice(0, 5).map((x) => (
                <Avatar key={x.id} person={x.user} size="sm" />
              ))}
            </span>
            <span className="muted">
              参加者{roster.joined.reduce((sum, x) => sum + 1 + x.guest_count, 0)}人を{showMembers ? "閉じる" : "見る"}
              {roster.waitlist_count > 0 && `・キャンセル待ち${roster.waitlist_count}人`}
              {roster.pending_count > 0 && `・承認待ち${roster.pending_count}人`}
            </span>
          </button>
          {showMembers && (
            <ul className="list">
              {roster.joined.map((x) => (
                <li key={x.id}>
                  {user ? (
                    <div className="member-row">
                      <Link to={`/users/${x.user.id}`} className="list-row grow">
                        <Avatar person={x.user} />
                        <span className="grow">
                          {x.user.nickname}
                          {x.guest_count > 0 && <span className="muted"> +{x.guest_count}</span>}
                        </span>
                        {x.user.id === game.host.id && <span className="tag">ホスト</span>}
                        {x.is_substitute && <span className="tag warn">急募</span>}
                        {x.confirm_by && <span className="tag gray">確認待ち</span>}
                      </Link>
                      {isHost && open && x.user.id !== game.host.id && (
                        <RemovePlayer nickname={x.user.nickname} busy={p.busy} onRemove={() => p.remove(x.id)} />
                      )}
                    </div>
                  ) : (
                    <div className="list-row">
                      <Avatar person={x.user} />
                      <span className="grow">
                        {x.user.nickname}
                        {x.guest_count > 0 && <span className="muted"> +{x.guest_count}</span>}
                      </span>
                      {x.user.id === game.host.id && <span className="tag">ホスト</span>}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {isHost && <HostRequests game={game} p={p} open={open} />}
      {roster && <HostTransferPanel game={game} joined={roster.joined} open={open} />}
      {isHost && open && <CancelGame game={game} />}

      {joining && <JoinSheet game={game} p={p} onClose={() => setJoining(false)} />}
    </Screen>
  );
}

/** Where check-in stands for a seated player, with the way to the check-in screen. */
function CheckInEntry({ game, substitute }: { game: GameDetail; substitute: boolean }) {
  const now = Date.now();
  const usual = checkInWindow(game.starts_at);
  const opens = usual.opens;
  // A substitute arrives during the game and checks in until it ends.
  const closes = substitute ? new Date(game.ends_at).getTime() : usual.closes;
  // After the window, the same screen collects answers about who was there.
  const reviewUntil = new Date(game.ends_at).getTime() + 24 * 3_600_000;
  // Shown from the day before; until then the game's time on the card is enough.
  if (game.status === "FINISHED" || now > reviewUntil || now < opens - 24 * 3_600_000) return null;
  const open = now >= opens && now <= closes;
  return (
    <Link to={`/games/${game.id}/check-in`} className={open ? "card accent" : "card"}>
      <div className="row between">
        <div>
          <div className="card-title">{now > closes ? "出席の確認" : "チェックイン"}</div>
          <div className="muted">
            {now > closes
              ? "チェックインしていない参加者が来ていたか回答できます"
              : `${formatTimeRange(new Date(opens).toISOString(), new Date(closes).toISOString())}に会場で`}
          </div>
        </div>
        <span className={open ? "btn2 small primary" : "btn2 small"}>{open ? "チェックイン" : "開く"}</span>
      </div>
    </Link>
  );
}

/** Right after posting: share the game on LINE or copy its link. */
function PublishedCard({ game }: { game: GameDetail }) {
  const [copied, setCopied] = useState(false);
  const url = `${window.location.origin}/games/${game.id}`;
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  const text = `${game.title}\n${when}\n${url}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  const post = `${game.title}\n${when}\n${hashtag}`;
  return (
    <div className="card published">
      <div className="row published-head">
        <span className="published-icon">
          <Icon name="check" size={18} />
        </span>
        <div className="grow">
          <div className="card-title">試合を公開しました</div>
          <div className="muted small">
            {game.current_count > 1
              ? `一緒に行く${game.current_count - 1}人に参加確認の通知を送りました。30分以内に確認されると確定します。`
              : "SNSで共有して参加者を集めましょう"}
          </div>
        </div>
      </div>
      <div className="stack">
        <div className="row">
          <a className="btn2 grow line-share" href={`https://line.me/R/share?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">
            <LineMark />
            LINEで共有
          </a>
          <a
            className="btn2 grow x-share"
            href={`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`}
            target="_blank"
            rel="noreferrer"
          >
            <XMark />
            Xで共有
          </a>
        </div>
        <button
          className="btn2 block"
          onClick={() => navigator.clipboard?.writeText(url).then(() => setCopied(true))}
        >
          <Icon name="share" size={16} />
          {copied ? "コピーしました" : "リンクをコピー"}
        </button>
      </div>
    </div>
  );
}
