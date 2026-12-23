import { useState } from "react";
import { PARTICIPATION_STATUS_LABELS } from "../../labels";
import { standingOf } from "../../myStanding";
import { sportCover } from "../../sportCover";
import { checkInWindow, formatDate, formatTime, formatTimeRange } from "../../time";
import type { GameDetail, Participation } from "../../types/api";
import { Icon } from "../ui/Icon";
import { StandingHeader } from "./StandingHeader";

type Props = {
  me: Participation;
  group: Participation[];
  open: boolean;
  busy: boolean;
  onLeave: () => void;
  onAccept: () => void;
  onConfirm: () => void;
  /** Bring fewer guests (at once), or ask the host for more. */
  onReduceGuests: (guests: number) => void;
  /** The most guests one player may bring to this game. */
  maxGuests: number;
  /** Open on the question whether to leave. */
  asking?: boolean;
  /** With the game, a seated player gets its photo, a big check and the facts for the day. */
  game?: GameDetail;
  mapUrl?: string | null;
};

/** The viewer's own entry: an invitation to answer, a held seat to accept, and leaving. */
export function MyStatus({ me, group, open, busy, onLeave, onAccept, onConfirm, onReduceGuests, maxGuests, asking = false, game, mapUrl }: Props) {
  const [confirming, setConfirming] = useState(asking);
  const [reducing, setReducing] = useState(false);
  const others = group.filter((m) => m.id !== me.id);
  const invited = !!me.confirm_by;
  // A seated player may ask the host for more guests; anyone may bring fewer at once.
  const canAskMore = me.status === "JOINED" && !invited && maxGuests > me.guest_count;
  const guestChoices = Array.from({ length: (canAskMore ? maxGuests : me.guest_count - 1) + 1 }, (_, n) => n).filter(
    (n) => n !== me.guest_count,
  );
  const standing = standingOf(me);
  // Coloured by where the player stands: the same colour as its label.
  const cardClass = standing ? `card mine-status st-${standing.kind}` : "card soft";

  if (invited) {
    // Brought along by a friend (or listed by the host): nothing is final until they say yes.
    const by = others.length > 0 ? `${others.map((m) => m.user.nickname).join("、")}さん` : "ホスト";
    return (
      <div className={cardClass}>
        {standing && <StandingHeader standing={standing} />}
        <div className="strong">{formatTime(me.confirm_by!)}までに回答</div>
        <p className="muted">
          {by}があなたを一緒に申し込みました。参加するなら確認してください。回答がないと枠は自動で解放されます。断っても記録は残りません。
        </p>
        {me.status !== "JOINED" && (
          <p className="muted">
            今の状態: {PARTICIPATION_STATUS_LABELS[me.status]}
            {me.status === "WAITLISTED" && me.waitlist_position && `・${me.waitlist_position}番目`}
          </p>
        )}
        {open && (
          <div className="row">
            <button className="btn2 primary grow" disabled={busy} onClick={onConfirm}>
              参加する
            </button>
            <button className="btn2 grow" disabled={busy} onClick={onLeave}>
              断る
            </button>
          </div>
        )}
      </div>
    );
  }

  // A seat that is theirs: celebrated, with what they need for the day; the rest stays below.
  const seatedLook = standing?.kind === "joined" && game;
  return (
    <div className={seatedLook ? "seated-panel" : cardClass}>
      {seatedLook ? <SeatedHero game={game} mapUrl={mapUrl} /> : standing && <StandingHeader standing={standing} />}
      {me.offer_expires_at ? (
        <>
          <div className="strong">{formatTime(me.offer_expires_at)}までに承諾</div>
          <p className="muted">時間を過ぎると次の方に案内されます。見送っても記録は残りません。</p>
          <button className="btn warn" disabled={busy} onClick={onAccept}>
            承諾して参加確定
          </button>
        </>
      ) : (
        <>
          {!standing && <div className="card-title">{PARTICIPATION_STATUS_LABELS[me.status]}</div>}
          {me.status === "PENDING" && (
            <p className="muted">
              まだ参加は確定していません。ホストが承認すると確定し、通知でお知らせします。
              {me.guest_count > 0 && "残り枠が申し込んだ人数より少なくなると、申し込みは自動で取り消されます。"}
            </p>
          )}
          {me.status === "WAITLISTED" && <p className="muted">空きが出ると順番に通知でお知らせします。</p>}
        </>
      )}
      {(me.guest_count > 0 || canAskMore) && (
        <div className="row wrap">
          <span className="grow muted">
            {me.guest_count > 0
              ? `同行者 +${me.guest_count}人(来られなかった場合はあなたの無断欠席になります)`
              : "同行者なし"}
          </span>
          {open &&
            (reducing ? (
              <span className="row wrap">
                {guestChoices.map((n) => (
                  <button
                    key={n}
                    className="btn2 small"
                    disabled={busy}
                    onClick={() => {
                      onReduceGuests(n);
                      setReducing(false);
                    }}
                  >
                    {n === 0 ? "なし" : `+${n}人`}
                  </button>
                ))}
                <button className="btn2 small" onClick={() => setReducing(false)}>
                  やめる
                </button>
              </span>
            ) : (
              <button className="text-btn small" onClick={() => setReducing(true)}>
                {canAskMore ? "人数を変更" : "人数を減らす"}
              </button>
            ))}
          {open && reducing && canAskMore && (
            <p className="muted">増やす場合はホストの承認が必要です。承認されるまでは今の人数のままです。</p>
          )}
        </div>
      )}
      {me.requested_guest_count != null && (
        <div className="row wrap">
          <span className="grow">同行者を+{me.requested_guest_count}人に増やす申請中(ホストの承認待ち)</span>
          {open && (
            <button className="text-btn small" disabled={busy} onClick={() => onReduceGuests(me.guest_count)}>
              申請を取り消す
            </button>
          )}
        </div>
      )}
      {others.length > 0 && (
        <p className="muted">
          一緒に申し込み: {others.map((m) => m.user.nickname).join("、")}(キャンセルしても友達の参加はそのままです)
        </p>
      )}
      {open &&
        (confirming ? (
          <div className="row wrap">
            <span className="grow">{me.status === "JOINED" ? "参加をキャンセルしますか?" : "申し込みを取り消しますか?"}</span>
            <button className="btn2 small danger" disabled={busy} onClick={onLeave}>
              はい
            </button>
            <button className="btn2 small" onClick={() => setConfirming(false)}>
              やめる
            </button>
          </div>
        ) : (
          <button
            className={me.status === "JOINED" ? `text-btn danger ${seatedLook ? "self-center" : "self-start"}` : "text-btn muted self-start"}
            onClick={() => setConfirming(true)}
          >
            {me.status === "JOINED" ? "参加をキャンセル" : me.offer_expires_at ? "今回は見送る" : "申し込みを取り消す"}
          </button>
        ))}
    </div>
  );
}

/** The top of a seated player's sheet: the game's photo, a big check, then when, where and check-in. */
function SeatedHero({ game, mapUrl }: { game: GameDetail; mapUrl?: string | null }) {
  const cover = sportCover(game.sport.code, game.sport.name, game.id);
  const photo = game.cover_url ?? cover.photo;
  const checkIn = checkInWindow(game.starts_at);
  const place = game.venue?.name ?? game.place_name;
  return (
    <>
      <div className="seated-hero" style={{ backgroundImage: photo ? `url(${photo})` : cover.gradient }}>
        <span className="seated-check">
          <Icon name="check" size={38} />
        </span>
        <span className="seated-sub">あなたの席は確保されています</span>
        <span className="seated-title">参加確定</span>
      </div>
      <div className="seated-tiles">
        <div className="seated-tile">
          <span className="seated-tile-label">
            <Icon name="calendar" size={15} />
            日時
          </span>
          <span className="seated-tile-value">{formatDate(game.starts_at)}</span>
          <span className="muted small">{formatTimeRange(game.starts_at, game.ends_at)}</span>
        </div>
        {mapUrl ? (
          <a className="seated-tile" href={mapUrl} target="_blank" rel="noreferrer">
            <span className="seated-tile-label">
              <Icon name="pin" size={15} />
              会場
            </span>
            <span className="seated-tile-value clamp">{place}</span>
            <span className="small seated-link">地図を開く</span>
          </a>
        ) : (
          <div className="seated-tile">
            <span className="seated-tile-label">
              <Icon name="pin" size={15} />
              会場
            </span>
            <span className="seated-tile-value clamp">{place}</span>
          </div>
        )}
      </div>
      <div className="seated-tile row">
        <span className="seated-qr">
          <Icon name="qr" size={20} />
        </span>
        <span className="grow">
          <span className="strong block">チェックイン {formatTimeRange(new Date(checkIn.opens).toISOString(), new Date(checkIn.closes).toISOString())}</span>
          <span className="muted small block">当日、会場で</span>
        </span>
      </div>
    </>
  );
}
