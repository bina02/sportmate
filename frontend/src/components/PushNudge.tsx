import { useState } from "react";
import { usePushNotifications } from "../hooks/usePwa";

const DISMISSED = "sportmate.push-nudge-dismissed";

/** Asks once, where it matters: seat offers and cancellations come to the games listed here. */
export function PushNudge() {
  const push = usePushNotifications();
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED) === "1");
  if (dismissed || push.state !== "off") return null;

  const dismiss = () => {
    localStorage.setItem(DISMISSED, "1");
    setDismissed(true);
  };
  return (
    <div className="card accent">
      <div className="card-title">通知をオンにしませんか</div>
      <p className="muted">キャンセル待ちの空き枠は数分で次の人に回ります。通知があれば見逃しません。</p>
      <div className="row">
        <button className="btn2 small primary" onClick={push.enable} disabled={push.busy}>
          オンにする
        </button>
        <button className="text-btn muted" onClick={dismiss}>
          今はしない
        </button>
      </div>
    </div>
  );
}
