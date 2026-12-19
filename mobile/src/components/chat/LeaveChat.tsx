import { useMutation, useQueryClient } from "@tanstack/react-query";
import { leaveConversation } from "../../api/chat";
import { conversationsKey } from "../../hooks/useLiveEvents";
import type { Conversation } from "../../types/api";
import { Alert, Btn2, Button, Row, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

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
      <T strong numberOfLines={1}>
        {conversation.title}
      </T>
      <T muted>チャット一覧から消え、このチャットの新しいメッセージも届かなくなります。退出したチャットには戻れません。</T>
      {leave.isError && <Alert>退出できませんでした。画面を更新してもう一度お試しください。</Alert>}
      <Row>
        <Button variant="danger" title="退出する" disabled={leave.isPending} onPress={() => leave.mutate()} style={{ flex: 1, alignSelf: "auto" }} />
        <Btn2 grow title="やめる" onPress={onClose} style={{ height: 54 }} />
      </Row>
    </Sheet>
  );
}
