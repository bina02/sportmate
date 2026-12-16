import { useMutation, useQueryClient } from "@tanstack/react-query";
import { leaveConversation } from "../../api/chat";
import { conversationsKey } from "../../hooks/useLiveEvents";
import type { Conversation } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/** Asks before leaving the chat of a game that has ended or was cancelled. */
export function LeaveChatSheet({
  conversation,
  onClose,
  onLeft,
}: {
  conversation: Conversation;
  onClose: () => void;
  onLeft?: () => void;
}) {
  const queryClient = useQueryClient();
  const leave = useMutation({
    mutationFn: () => leaveConversation(conversation.id),
    onSuccess: () => {
      queryClient.setQueryData<Conversation[]>(conversationsKey, (list) => list?.filter((c) => c.id !== conversation.id));
      queryClient.invalidateQueries({ queryKey: conversationsKey });
      queryClient.removeQueries({ queryKey: ["conversation", "game", conversation.game_id] });
      onClose();
      onLeft?.();
    },
  });

  return (
    <Sheet title="チャットから退出しますか?" onClose={onClose}>
      <p className="strong ellipsis">{conversation.title}</p>
      <p className="muted">
        チャット一覧から消え、このチャットの新しいメッセージも届かなくなります。退出したチャットには戻れません。
      </p>
      {leave.isError && <p className="alert error">退出できませんでした。画面を更新してもう一度お試しください。</p>}
      <div className="row">
        <button className="btn danger grow" disabled={leave.isPending} onClick={() => leave.mutate()}>
          退出する
        </button>
        <button className="btn2 grow" onClick={onClose}>
          やめる
        </button>
      </div>
    </Sheet>
  );
}
