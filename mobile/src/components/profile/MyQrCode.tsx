import { View } from "react-native";
import QRCode from "react-native-qrcode-svg";
import { webUrl } from "../../lib/config";
import type { MyProfile } from "../../types/api";
import { Btn2, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

/**
 * The user's own code for adding them as a friend on the spot. It is a link to their
 * profile, so any phone camera can scan it; the profile has the request button.
 * The link carries the account's number, not the ID, so it survives an ID change.
 */
export function MyQrCode({ user, onClose }: { user: MyProfile; onClose: () => void }) {
  return (
    <Sheet title="マイQRコード" onClose={onClose}>
      <View style={{ alignItems: "center", gap: 12 }}>
        <View style={{ padding: 14, backgroundColor: "#fff", borderRadius: 16 }}>
          <QRCode value={webUrl(`/users/${user.id}`)} size={200} />
        </View>
        <View style={{ alignItems: "center" }}>
          <T strong>{user.nickname}</T>
          <T muted>@{user.handle}</T>
        </View>
      </View>
      <T muted>相手のスマホのカメラで読み取ってもらうと、あなたのプロフィールが開き、フレンド申請を送れます。</T>
      <Btn2 block title="閉じる" onPress={onClose} />
    </Sheet>
  );
}
