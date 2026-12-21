import { useEffect } from "react";
import { useNavigate } from "react-router";
import { markNotificationRead } from "../api/notifications";
import { useGameDetail } from "../hooks/useGameDetail";
import { formatDayTime } from "../time";
import type { NotificationKind } from "../types/api";
import { Icon } from "./ui/Icon";

/** A confirmation that just arrived over the live connection. */
export type Confirmation = { notificationId: number; kind: NotificationKind; gameId: number };

const TITLES: Partial<Record<NotificationKind, string>> = {
  REQUEST_APPROVED: "参加が確定しました",
  SEAT_CONFIRMED: "参加が確定しました",
  GAME_CONFIRMED: "開催が決まりました",
};

/** The banner's heading for a notification kind, or null for kinds that get no banner. */
export function confirmationTitle(kind: NotificationKind): string | null {
  return TITLES[kind] ?? null;
}

const SHOW_MS = 4_000;

/**
 * The card that drops in at the top of the screen when one of your games is confirmed.
 * It hides itself after a few seconds; tapping it opens the game and marks the
 * notification read, since the banner already told the user about it.
 */
export function ConfirmBanner({ confirmation, onClose }: { confirmation: Confirmation; onClose: () => void }) {
  const navigate = useNavigate();
  const game = useGameDetail(confirmation.gameId).data;

  useEffect(() => {
    const timer = setTimeout(onClose, SHOW_MS);
    return () => clearTimeout(timer);
  }, [confirmation.notificationId, onClose]);

  const open = () => {
    onClose();
    markNotificationRead(confirmation.notificationId).catch(() => {});
    navigate(`/games/${confirmation.gameId}`);
  };

  return (
    <div className="confirm-banner-wrap" role="status" aria-live="polite">
      <button type="button" className="confirm-banner" key={confirmation.notificationId} onClick={open}>
        <span className="confirm-banner-icon">
          <Icon name="check" size={20} />
        </span>
        <span className="confirm-banner-text">
          <b>{confirmationTitle(confirmation.kind)}</b>
          {game && (
            <small>
              <span className="confirm-banner-game">{game.title}</span>・{formatDayTime(game.starts_at)}
            </small>
          )}
        </span>
        <span className="confirm-banner-go">
          見る
          <Icon name="forward" size={16} />
        </span>
      </button>
    </div>
  );
}
