import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";
import { GAME_LEVEL_LABELS, JOIN_POLICY_SHORT } from "../../lib/labels";
import type { GameSummary } from "../../types/api";
import { Row } from "../../ui/kit";
import { SportCover } from "../../ui/SportCover";
import { C, PAD } from "../../ui/theme";

/** The top of a game's page: its picture with the title, and what kind of game it is in one line. */
export function GameHero({ game, badge, children }: { game: GameSummary; badge?: ReactNode; children?: ReactNode }) {
  return (
    <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="hero" style={{ marginHorizontal: -PAD, marginTop: -16 }}>
      {children}
      <View style={s.text}>
        {badge && <Row>{badge}</Row>}
        <Text style={s.title}>{game.title}</Text>
        {game.tagline && <Text style={s.tagline}>{game.tagline}</Text>}
        <Text style={s.sub}>{[game.sport.name, GAME_LEVEL_LABELS[game.skill_level], JOIN_POLICY_SHORT[game.join_policy]].join("・")}</Text>
      </View>
    </SportCover>
  );
}

const s = StyleSheet.create({
  text: { position: "absolute", left: PAD, right: PAD, bottom: 14, gap: 6 },
  title: { fontSize: 25, lineHeight: 33, fontWeight: "900", color: "#fff" },
  tagline: { fontSize: 14, lineHeight: 21, color: "#fff" },
  sub: { fontSize: 13, lineHeight: 18, color: C.text2 },
});
