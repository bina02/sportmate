import { useEffect } from "react";
import { useNavigate } from "react-router";
import { markNotificationRead } from "../api/notifications";
import { useGameDetail } from "../hooks/useGameDetail";
import { formatDayTime } from "../time";
import type { Confirmation } from "../confirmBanner";
import { Icon } from "./ui/Icon";

const SHOW_MS = 4_000;

/**
 * The card that drops in at the top of the screen when one of your games is confirmed.
 * It hides itself after a few seconds; tapping it opens the game and marks the
 * notification (if any) read, since the banner already told the user about it.
 */
export function ConfirmBanner({ confirmation, onClose }: { confirmation: Confirmation; onClose: () => void }) {
  const navigate = useNavigate();
  const game = useGameDetail(confirmation.gameId).data;

  useEffect(() => {
    const timer = setTimeout(onClose, SHOW_MS);
    return () => clearTimeout(timer);
  }, [confirmation, onClose]);

  const open = () => {
    onClose();
    if (confirmation.notificationId !== undefined) markNotificationRead(confirmation.notificationId).catch(() => {});
    navigate(`/games/${confirmation.gameId}`);
  };

  return (
    <div className="confirm-banner-wrap" role="status" aria-live="polite">
      <button type="button" className="confirm-banner"  onClick={open}>
        <span className="confirm-banner-icon">
          <Icon name="check" size={20} />
        </span>
        <span className="confirm-banner-text">
          <b>{confirmation.title}</b>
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
