import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { reportErrorMessage } from "../../api/errors";
import { createReport } from "../../api/reports";
import { REPORT_REASON_LABELS } from "../../labels";
import type { Member, ReportReason } from "../../types/api";
import { Icon } from "../ui/Icon";
import { Sheet } from "../ui/Sheet";

const REASONS = Object.keys(REPORT_REASON_LABELS) as ReportReason[];

/**
 * Report a player: pick one reason and send. "ブロックもする" is ticked by default.
 * A report from a chat message or a game carries it, so the admin sees what it is about.
 */
export function ReportSheet({
  target,
  messageId,
  gameId,
  onClose,
  onReported,
}: {
  target: Pick<Member, "id" | "nickname">;
  messageId?: number;
  gameId?: number;
  onClose: () => void;
  onReported: (blocked: boolean) => void;
}) {
  const [reason, setReason] = useState<ReportReason | null>(null);
  const [block, setBlock] = useState(true);
  const queryClient = useQueryClient();
  const send = useMutation({
    mutationFn: () =>
      createReport({ user_id: target.id, reason: reason!, message_id: messageId, game_id: gameId, block }),
    onSuccess: () => {
      if (block) {
        for (const key of ["friends", "blocks", "user", "games", "game", "conversations", "messages"]) {
          queryClient.invalidateQueries({ queryKey: [key] });
        }
      }
      onReported(block);
    },
  });

  return (
    <Sheet title={`${target.nickname}さんを通報`} onClose={onClose}>
      <ul className="report-reasons">
        {REASONS.map((r) => (
          <li key={r}>
            <button className={r === reason ? "on" : undefined} aria-pressed={r === reason} onClick={() => setReason(r)}>
              {REPORT_REASON_LABELS[r]}
              {r === reason && <Icon name="check" size={20} />}
            </button>
          </li>
        ))}
      </ul>
      <label className="check-row">
        <input type="checkbox" checked={block} onChange={(e) => setBlock(e.target.checked)} />
        ブロックもする
      </label>
      {send.isError && <p className="alert error">{reportErrorMessage(send.error)}</p>}
      <button className="btn danger" disabled={reason === null || send.isPending} onClick={() => send.mutate()}>
        通報する
      </button>
    </Sheet>
  );
}

/** The ⋯ menu on someone's profile: report or block. */
export function UserMenuSheet({
  nickname,
  onReport,
  onBlock,
  onClose,
}: {
  nickname: string;
  onReport: () => void;
  onBlock: () => void;
  onClose: () => void;
}) {
  return (
    <Sheet title={`${nickname}さん`} onClose={onClose}>
      <button className="share-copy danger-text" onClick={onReport}>
        <span className="share-icon">
          <Icon name="flag" />
        </span>
        通報する
      </button>
      <div className="share-divider" />
      <button className="share-copy" onClick={onBlock}>
        <span className="share-icon">
          <Icon name="ban" />
        </span>
        ブロックする
      </button>
    </Sheet>
  );
}
