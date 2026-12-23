import * as Clipboard from "expo-clipboard";
import { useState, type ReactNode } from "react";
import { Linking, Pressable, Share, StyleSheet, View } from "react-native";
import { webUrl } from "../../lib/config";
import { formatGameTime } from "../../lib/time";
import type { GameDetail } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { T } from "../../ui/kit";
import { LineMark, XMark } from "../../ui/marks";
import { Sheet } from "../../ui/Sheet";
import { C } from "../../ui/theme";

/** Share the game: LINE, X, the link and the phone's own share menu, side by side. */
export function ShareSheet({ game, onClose }: { game: GameDetail; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const url = webUrl(`/games/${game.id}`);
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  const text = `${game.title}\n${when}\n${url}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  const post = `${game.title}\n${when}\n${hashtag}`;
  return (
    <Sheet title="試合を共有" onClose={onClose}>
      <View style={s.targets}>
        <Target label="LINE" style={{ backgroundColor: "#06c755", borderColor: "#06c755" }} onPress={() => Linking.openURL(`https://line.me/R/share?text=${encodeURIComponent(text)}`)}>
          <LineMark size={28} />
        </Target>
        <Target
          label="X"
          style={{ backgroundColor: "#000" }}
          onPress={() => Linking.openURL(`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`)}
        >
          <XMark size={20} />
        </Target>
        <Target label={copied ? "コピー済み" : "リンク"} onPress={() => Clipboard.setStringAsync(url).then(() => setCopied(true))}>
          <Icon name={copied ? "check" : "link"} />
        </Target>
        <Target label="その他" onPress={() => Share.share({ message: text })}>
          <Icon name="more" />
        </Target>
      </View>
    </Sheet>
  );
}

function Target({ label, onPress, style, children }: { label: string; onPress: () => void; style?: object; children: ReactNode }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} style={({ pressed }) => [s.target, pressed && { opacity: 0.7 }]}>
      <View style={[s.icon, style]}>{children}</View>
      <T small strong>
        {label}
      </T>
    </Pressable>
  );
}

const s = StyleSheet.create({
  targets: { flexDirection: "row", justifyContent: "space-around", paddingTop: 4, paddingBottom: 8 },
  target: { flex: 1, alignItems: "center", gap: 8 },
  icon: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", backgroundColor: C.surface, borderWidth: 1, borderColor: C.input },
});
