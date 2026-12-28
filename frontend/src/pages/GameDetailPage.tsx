import { useEffect, useState } from "react";
import { participationErrorMessage } from "../api/errors";
import { Link, Navigate, useLocation, useParams } from "react-router";
import { Sheet } from "../components/ui/Sheet";
import { viewerStatus } from "../gameStatus";
import { BookingAction } from "../components/game/BookingAction";
import { CancelGame } from "../components/game/CancelGame";
import { EditGame } from "../components/game/EditGame";
import { CoverEditor } from "../components/game/CoverEditor";
import { GameDetailsSheet } from "../components/game/GameDetailsSheet";
import { GameHero } from "../components/game/GameHero";
import { GameInfoCard } from "../components/game/GameInfoCard";
import { HostRequests } from "../components/game/HostRequests";
import { JoinSheet } from "../components/game/JoinSheet";
import { VenueMap } from "../components/place/PlacePicker";
import { ShareSheet } from "../components/game/ShareSheet";
import { HostGuests } from "../components/game/HostGuests";
import { MyStatus } from "../components/game/MyStatus";
import { RemovePlayer } from "../components/game/RemovePlayer";
import { UrgentCall } from "../components/game/UrgentCall";
import { HostTransferPanel } from "../components/HostTransferPanel";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useGameDetail } from "../hooks/useGameDetail";
import { useParticipation } from "../hooks/useParticipation";
import { CANCEL_REASON_MESSAGES } from "../labels";
import { standingOf } from "../myStanding";
import { usePhoneGate } from "../phone/PhoneVerification";
import { checkInWindow, formatTimeRange } from "../time";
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
  const [showDetails, setShowDetails] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [hostMenu, setHostMenu] = useState(false);
  // Right after posting, a one-time pointer to where sharing moved.
  const [shareHint, setShareHint] = useState(!!created);
  useEffect(() => {
    if (!shareHint) return;
    const timer = setTimeout(() => setShareHint(false), 6000);
    return () => clearTimeout(timer);
  }, [shareHint]);
  // The viewer's own entry in a sheet; "leave" opens it on the question whether to leave.
  const [managing, setManaging] = useState<"view" | "leave" | null>(null);

  const roster = p.roster.data;
  const isHost = user?.id === game.host.id;
  const open = (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at) > new Date();
  const me = roster?.me ?? null;
  // A friend who was brought along is not in yet: no chat or check-in until they say yes.
  const seated = (me?.status === "JOINED" && !me.confirm_by) || isHost;
  const coords = game.venue?.lat && game.venue.lng ? game.venue : game.location;
  const mapUrl = coords ? `https://www.google.com/maps/search/?api=1&query=${coords.lat},${coords.lng}` : null;

  const mine = !!me && !!user && !isHost && game.status !== "CANCELLED";
  const standing = mine ? standingOf(me) : null;
  // Until the roster is here, a signed-in viewer may turn out to be in the game.
  const status =
    user && !roster
      ? null
      : viewerStatus(game, { me, isHost, lineGoesFirst: roster?.line_goes_first, pendingCount: roster?.pending_count });

  const seatsNote = roster && [
    roster.waitlist_count > 0 && `キャンセル待ち${roster.waitlist_count}人`,
    roster.pending_count > 0 && `承認待ち${roster.pending_count}人`,
  ].filter(Boolean).join("・");

  let footer = null;
  if (seated && game.status !== "CANCELLED") {
    footer = (
      <div className="row">
        {standing && open && (
          <button className="btn2 footer-side" onClick={() => setManaging("view")}>
            参加管理
          </button>
        )}
        <Link to={`/games/${game.id}/chat`} className="btn grow">
          <Icon name="chat" size={18} />
          チャットを開く
        </Link>
      </div>
    );
  } else if (standing && open) {
    footer =
      standing.kind === "answer" ? (
        <div className="row">
          <button className="btn2 footer-side" disabled={p.busy} onClick={() => p.leave()}>
            断る
          </button>
          <button className="btn grow" disabled={p.busy} onClick={() => requireVerifiedPhone(p.confirm)}>
            参加する
          </button>
        </div>
      ) : standing.kind === "offer" ? (
        <div className="row">
          <button className="btn2 footer-side" disabled={p.busy} onClick={() => setManaging("leave")}>
            見送る
          </button>
          <button className="btn grow offer" disabled={p.busy} onClick={p.acceptOffer}>
            承諾して参加確定
          </button>
        </div>
      ) : (
        <button className="btn2 footer-wide" disabled={p.busy} onClick={() => setManaging("leave")}>
          申し込みを取り消す
        </button>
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

  const shareable = game.status === "OPEN" || game.status === "CONFIRMED";
  const hostTools = isHost && open;
  const actions = (shareable || hostTools) && (
    <>
      {shareable && (
        <span className="share-anchor">
          <button
            className="icon-btn"
            aria-label="共有"
            onClick={() => {
              setShareHint(false);
              setSharing(true);
            }}
          >
            <Icon name="share" />
          </button>
          {shareHint && (
            <button className="share-hint" onClick={() => setShareHint(false)}>
              LINE・X・リンクはここから
            </button>
          )}
        </span>
      )}
      {hostTools && (
        <button className="icon-btn" aria-label="ホスト管理" onClick={() => {
            setShareHint(false);
            setHostMenu(true);
          }}>
          <Icon name="more" />
        </button>
      )}
    </>
  );

  return (
    <Screen title="試合詳細" back actions={actions} footer={footer}>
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

      <GameHero game={game}>
        {isHost && (game.status === "OPEN" || game.status === "CONFIRMED") && <CoverEditor game={game} />}
      </GameHero>

      {created && <PublishedNote game={game} />}

      {roster && <UrgentCall game={game} isHost={isHost} seated={seated} />}
      {me?.status === "JOINED" && !me.confirm_by && game.status !== "CANCELLED" && (
        <CheckInEntry game={game} substitute={me.is_substitute} />
      )}

      <GameInfoCard
        game={{ ...game, place_name: game.venue?.name ?? game.place_name }}
        status={status}
        onStatus={standing ? () => setManaging("view") : undefined}
        mapUrl={mapUrl}
        onMembers={roster ? () => setShowMembers(true) : undefined}
        seatsNote={seatsNote}
        host={game.host.nickname}
        hostTo={user ? `/users/${game.host.id}` : undefined}
        onDetails={() => setShowDetails(true)}
        detailsNote={game.notes ? "持ち物・ルール・参加条件" : "参加条件・最少人数・会場"}
      />

      {!joining && !managing && p.error && <p className="alert error">{participationErrorMessage(p.error)}</p>}

      {isHost && <HostRequests game={game} p={p} open={open} />}
      {isHost && open && game.booking_status === "PENDING" && <BookingAction game={game} />}
      {/* A player asked to take over the game answers here; the host's own side is in the menu. */}
      {roster && !isHost && <HostTransferPanel game={game} joined={roster.joined} open={open} />}

      {sharing && <ShareSheet game={game} onClose={() => setSharing(false)} />}
      {hostMenu && hostTools && (
        <Sheet title="ホスト管理" onClose={() => setHostMenu(false)}>
          <EditGame game={game} />
          {roster && (
            <HostGuests
              guests={me?.guest_count ?? 0}
              seatsLeft={game.capacity - game.current_count}
              open={open}
              busy={p.busy}
              onChange={(n) => p.setGuests(n)}
            />
          )}
          {roster && <HostTransferPanel game={game} joined={roster.joined} open={open} />}
          <CancelGame game={game} />
        </Sheet>
      )}

      {joining && <JoinSheet game={game} p={p} onClose={() => setJoining(false)} />}
      {managing && standing && me && (
        <Sheet title={standing.kind === "joined" ? "参加管理" : "申し込みの管理"} onClose={() => setManaging(null)}>
          <MyStatus
            me={me}
            group={roster?.my_group ?? []}
            open={open}
            busy={p.busy}
            onLeave={() => p.leave(() => setManaging(null))}
            onAccept={p.acceptOffer}
            onConfirm={() => {
              setManaging(null);
              requireVerifiedPhone(p.confirm);
            }}
            onReduceGuests={(n) => p.reduceGuests(n)}
            maxGuests={game.max_group_size - 1}
            asking={managing === "leave"}
            game={game}
            mapUrl={mapUrl}
          />
          {p.error && <p className="alert error">{participationErrorMessage(p.error)}</p>}
        </Sheet>
      )}
      {showMembers && roster && (
        <Sheet
          title={`参加者 ${roster.joined.reduce((sum, x) => sum + (x.left_early ? 0 : 1 + x.guest_count), 0)}人`}
          onClose={() => setShowMembers(false)}
        >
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
                      {x.left_early && <span className="tag gray">途中離脱</span>}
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
                    {x.left_early && <span className="tag gray">途中離脱</span>}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      {showDetails && (
        <GameDetailsSheet game={game} onClose={() => setShowDetails(false)}>
          {coords && <VenueMap at={{ lat: Number(coords.lat), lng: Number(coords.lng) }} name={game.venue?.name ?? game.place_name} />}
        </GameDetailsSheet>
      )}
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

/** Right after posting: one line saying the game is up, and who still has to say yes. */
function PublishedNote({ game }: { game: GameDetail }) {
  return (
    <div className="published-note" role="status">
      <span className="published-icon">
        <Icon name="check" size={16} />
      </span>
      <div className="grow">
        <div className="strong">試合を公開しました</div>
        <div className="small">
          {game.current_count > 1
            ? `一緒に行く${game.current_count - 1}人の参加確認待ち(30分以内)`
            : "右上の共有から参加者を集めましょう"}
        </div>
      </div>
    </div>
  );
}
