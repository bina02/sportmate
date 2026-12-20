import { useState } from "react";
import { usePushNotifications } from "../hooks/usePush";
import { storage } from "../lib/storage";
import { Btn2, Card, Row, T, TextBtn } from "../ui/kit";

const DISMISSED = "sportmate.push-nudge-dismissed";

/** Asks once, where it matters: seat offers and cancellations come to the games listed here. */
export function PushNudge() {
  const push = usePushNotifications();
  const [dismissed, setDismissed] = useState(() => storage.getItem(DISMISSED) === "1");
  if (dismissed || push.state !== "off") return null;

  const dismiss = () => {
    storage.setItem(DISMISSED, "1");
    setDismissed(true);
  };
  return (
    <Card tone="accent" title="通知をオンにしませんか">
      <T muted>キャンセル待ちの空き枠は数分で次の人に回ります。通知があれば見逃しません。</T>
      <Row>
        <Btn2 small primary title="オンにする" onPress={push.enable} disabled={push.busy} />
        <TextBtn muted title="今はしない" onPress={dismiss} />
      </Row>
    </Card>
  );
}
