import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import { reportErrorMessage } from "../../api/errors";
import { createReport } from "../../api/reports";
import { REPORT_REASON_LABELS } from "../../lib/labels";
import type { Member, ReportReason } from "../../types/api";
import { Icon, type IconName } from "../../ui/Icon";
import { Alert, Button, Check, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";
import { C } from "../../ui/theme";

const REASONS = Object.keys(REPORT_REASON_LABELS) as ReportReason[];
export const REPORTED = "通報しました。相手には伝わりません";

/**
 * Report a player: pick one reason and send. "ブロックもする" is ticked by default.
 * A report from a chat message carries it, so the admin sees what it is about.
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
    mutationFn: () => createReport({ user_id: target.id, reason: reason!, message_id: messageId, game_id: gameId, block }),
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
      <View>
        {REASONS.map((r, i) => (
          <Pressable
            key={r}
            onPress={() => setReason(r)}
            accessibilityRole="radio"
            accessibilityState={{ selected: r === reason }}
            style={[s.reason, i > 0 && s.line]}
          >
            <T style={r === reason ? s.on : s.label}>{REPORT_REASON_LABELS[r]}</T>
            {r === reason && <Icon name="check" size={20} color={C.primaryStrong} />}
          </Pressable>
        ))}
      </View>
      <Check label="ブロックもする" value={block} onChange={setBlock} />
      {send.isError && <Alert>{reportErrorMessage(send.error)}</Alert>}
      <Button variant="danger" title="通報する" disabled={reason === null || send.isPending} onPress={() => send.mutate()} />
    </Sheet>
  );
}

/** A row of a menu sheet: a round icon and a label. */
export function MenuRow({ icon, label, danger, onPress }: { icon: IconName; label: ReactNode; danger?: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" style={({ pressed }) => [s.row, pressed && { opacity: 0.7 }]}>
      <View style={s.icon}>
        <Icon name={icon} color={danger ? C.danger : C.text} />
      </View>
      <T strong color={danger ? C.danger : C.text}>
        {label}
      </T>
    </Pressable>
  );
}

export const MenuDivider = () => <View style={s.divider} />;

const s = StyleSheet.create({
  reason: { minHeight: 50, flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 4 },
  line: { borderTopWidth: 1, borderTopColor: C.input },
  label: { fontSize: 16, color: C.text },
  on: { fontSize: 16, color: C.primaryStrong, fontWeight: "700" },
  row: { flexDirection: "row", alignItems: "center", gap: 16 },
  icon: { width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", backgroundColor: "#2e323c" },
  divider: { height: 1, backgroundColor: C.input, marginHorizontal: -20 },
});
