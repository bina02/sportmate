import { QRCodeSVG } from "qrcode.react";
import type { MyProfile } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/**
 * The user's own code for adding them as a friend on the spot. It is a link to their
 * profile, so any phone camera can scan it; the profile has the request button.
 * The link carries the account's number, not the ID, so it survives an ID change.
 */
export function MyQrCode({ user, onClose }: { user: MyProfile; onClose: () => void }) {
  return (
    <Sheet title="マイQRコード" onClose={onClose}>
      <figure className="qr-box">
        <QRCodeSVG value={`${window.location.origin}/users/${user.id}`} size={200} />
        <figcaption className="center">
          <strong>{user.nickname}</strong>
          <br />
          <span className="muted">@{user.handle}</span>
        </figcaption>
      </figure>
      <p className="muted">
        相手のスマホのカメラで読み取ってもらうと、あなたのプロフィールが開き、フレンド申請を送れます。
      </p>
      <button className="btn2 block" onClick={onClose}>
        閉じる
      </button>
    </Sheet>
  );
}
