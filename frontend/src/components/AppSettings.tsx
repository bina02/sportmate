import { useState } from "react";
import { useInstall, usePushNotifications } from "../hooks/usePwa";
import { Sheet } from "./ui/Sheet";

const PUSH_NOTES: Record<string, string> = {
  on: "空き枠のお知らせや中止の連絡が、この端末に届きます。",
  off: "オンにすると、アプリを閉じていても空き枠や中止の連絡が届きます。",
  denied: "ブラウザの設定で通知がブロックされています。サイトの設定から許可してください。",
  "needs-install": "iPhone・iPadでは、ホーム画面に追加したアプリから通知をオンにできます。",
  unsupported: "このブラウザはプッシュ通知に対応していません。お知らせはアプリ内で確認できます。",
  unavailable: "現在プッシュ通知は利用できません。お知らせはアプリ内で確認できます。",
};

/** Home-screen install and push notifications, on the profile screen. */
export function AppSettings() {
  const install = useInstall();
  const push = usePushNotifications();
  const [guide, setGuide] = useState(false);

  return (
    <div className="stack">
      <div className="section-title">アプリの設定</div>
      {install.state !== "none" && (
        <div className="setting-row">
          <div className="grow">
            <div className="strong">ホーム画面に追加</div>
            <div className="muted">
              {install.state === "installed"
                ? "ホーム画面から使っています。"
                : "アプリのようにすぐ開けて、通知も受け取れます。"}
            </div>
          </div>
          {install.state === "prompt" && (
            <button className="btn2 small" onClick={install.install}>
              追加する
            </button>
          )}
          {install.state === "ios" && (
            <button className="btn2 small" onClick={() => setGuide(true)}>
              方法を見る
            </button>
          )}
        </div>
      )}

      <div className="setting-row">
        <div className="grow">
          <div className="strong">プッシュ通知</div>
          {push.state && <div className="muted">{PUSH_NOTES[push.state]}</div>}
          {push.failed && <div className="alert error small">設定できませんでした。もう一度お試しください。</div>}
        </div>
        {(push.state === "on" || push.state === "off") && (
          <label className="switch">
            <input
              type="checkbox"
              role="switch"
              aria-label="プッシュ通知"
              checked={push.state === "on"}
              disabled={push.busy}
              onChange={(e) => (e.target.checked ? push.enable() : push.disable())}
            />
            <span aria-hidden="true" />
          </label>
        )}
      </div>

      {guide && (
        <Sheet title="ホーム画面に追加する" onClose={() => setGuide(false)}>
          <ol className="steps">
            <li>Safariの画面下(iPadは右上)の共有ボタンをタップ</li>
            <li>「ホーム画面に追加」を選ぶ</li>
            <li>右上の「追加」をタップ</li>
          </ol>
          <p className="muted">追加したアイコンから開くと、プッシュ通知をオンにできます。</p>
          <button className="btn" onClick={() => setGuide(false)}>
            閉じる
          </button>
        </Sheet>
      )}
    </div>
  );
}
