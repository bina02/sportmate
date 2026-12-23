import type { ReactNode } from "react";
import { Linking } from "react-native";
import { BOOKING_STATUS_LABELS, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../../lib/labels";
import type { GameDetail, GameSummary } from "../../types/api";
import { Card, T, TextBtn } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";
import { InfoRow } from "./GameTabs";

type Props = {
  game: GameSummary & Pick<GameDetail, "min_players" | "notes"> & Partial<Omit<GameDetail, "host">>;
  onClose: () => void;
  /** The map, when the place has coordinates. */
  children?: ReactNode;
};

/** Everything about a game that its card leaves out. */
export function GameDetailsSheet({ game, onClose, children }: Props) {
  const booking = game.booking_status === "PENDING" ? `未予約(${BOOKING_STATUS_LABELS.PENDING})` : BOOKING_STATUS_LABELS[game.booking_status];
  const companions =
    game.max_group_size === undefined
      ? undefined
      : game.max_group_size > 1
        ? `同行者(未登録の友達)は1人につき${game.max_group_size - 1}人まで${game.guests_need_approval && game.join_policy === "FREE" ? "・同行者つきは承認制" : ""}`
        : "同行者なし・1人ずつの申し込みのみ";
  return (
    <Sheet title="くわしい情報" onClose={onClose}>
      {game.notes && (
        <Card title="持ち物・ルール">
          <T selectable>{game.notes}</T>
        </Card>
      )}
      <Card gap={0} style={{ paddingVertical: 4 }}>
        <InfoRow icon="star" title={GAME_LEVEL_LABELS[game.skill_level]} sub="レベル" />
        <InfoRow icon="users" title={JOIN_POLICY_LABELS[game.join_policy]} sub={companions} />
        {game.min_players && <InfoRow icon="hourglass" title={`最少${game.min_players}人`} sub="24時間前に人数を判定します" />}
        <InfoRow
          icon="building"
          title={booking + (game.court_no ? `・コート ${game.court_no}` : "")}
          sub="会場予約"
          last={!game.venue?.address}
          action={
            game.venue?.booking_url ? <TextBtn small title="予約ページ" onPress={() => Linking.openURL(game.venue!.booking_url!)} /> : undefined
          }
        />
        {game.venue?.address && <InfoRow icon="pin" title={game.venue.address} sub="住所" last />}
      </Card>
      {children}
    </Sheet>
  );
}
