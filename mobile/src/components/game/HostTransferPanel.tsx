import { useState } from "react";
import { useAuth } from "../../hooks/useAuth";
import { useHostTransfer } from "../../hooks/useHostTransfer";
import type { GameDetail, Participation } from "../../types/api";
import { Alert, Btn2, Card, Row, Stack, T, TextBtn } from "../../ui/kit";

/** The host hands the game to a seated player; that player accepts or declines. */
export function HostTransferPanel({ game, joined, open }: { game: GameDetail; joined: Participation[]; open: boolean }) {
  const { user } = useAuth();
  const seated = joined.some((p) => p.user.id === user?.id);
  const t = useHostTransfer(game.id, seated && open);
  const [choosing, setChoosing] = useState(false);
  if (!user || !seated || !open) return null;

  const isHost = user.id === game.host.id;
  const others = joined.filter((p) => p.user.id !== user.id);

  if (t.pending && t.pending.to_user.id === user.id) {
    return (
      <Card tone="warn" title="ホストの引き継ぎを依頼されています">
        <T muted>引き受けると、あなたがこの試合のホストになります。会場予約の引き継ぎは当事者同士で行ってください。</T>
        <Row>
          <Btn2 primary grow title="引き受ける" disabled={t.busy} onPress={t.accept} />
          <Btn2 grow title="断る" disabled={t.busy} onPress={t.decline} />
        </Row>
      </Card>
    );
  }
  if (!isHost) return null;

  return (
    <Stack>
      {t.failed && <Alert>操作できませんでした。画面を更新してもう一度お試しください。</Alert>}
      {t.pending ? (
        <Card tone="soft">
          <T>{t.pending.to_user.nickname}さんにホストの引き継ぎを依頼中です。</T>
          <Btn2 small title="依頼を取り消す" disabled={t.busy} onPress={t.withdraw} style={{ alignSelf: "flex-start" }} />
        </Card>
      ) : choosing ? (
        <Card title="ホストを引き継ぐ相手">
          <Row wrap>
            {others.map((p) => (
              <Btn2
                key={p.id}
                small
                title={p.user.nickname}
                disabled={t.busy}
                onPress={() => {
                  t.request(p.user.id);
                  setChoosing(false);
                }}
              />
            ))}
          </Row>
          <T muted>相手が引き受けるまで、ホストはあなたのままです。</T>
          <TextBtn muted title="やめる" style={{ alignSelf: "flex-start" }} onPress={() => setChoosing(false)} />
        </Card>
      ) : (
        others.length > 0 && <TextBtn title="ホストを他の参加者に引き継ぐ" style={{ alignSelf: "flex-start" }} onPress={() => setChoosing(true)} />
      )}
    </Stack>
  );
}
