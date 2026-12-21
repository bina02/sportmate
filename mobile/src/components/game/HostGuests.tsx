import { Btn2, Card, Row, T } from "../../ui/kit";

type Props = {
  /** Guests the host brings now. */
  guests: number;
  /** Seats nobody holds yet: the most the host can add. */
  seatsLeft: number;
  open: boolean;
  busy: boolean;
  onChange: (guests: number) => void;
};

/** The host's own guests: they take free seats at once, and can be dropped any time before the start. */
export function HostGuests({ guests, seatsLeft, open, busy, onChange }: Props) {
  return (
    <Card tone="soft" title="あなたの同行者(アプリ未登録の友達)">
      <Row>
        <Btn2 small title="−" disabled={!open || busy || guests === 0} onPress={() => onChange(guests - 1)} />
        <T strong center style={{ flex: 1 }}>
          {guests === 0 ? "なし" : `+${guests}人`}
        </T>
        <Btn2 small title="＋" disabled={!open || busy || seatsLeft <= 0} onPress={() => onChange(guests + 1)} />
      </Row>
      <T muted>
        {seatsLeft > 0 ? `空いている席(残り${seatsLeft})にすぐ入ります。` : "空いている席がないため、これ以上は増やせません。"}
        減らした分の席はキャンセル待ちの人に回ります。
      </T>
    </Card>
  );
}
