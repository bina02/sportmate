import * as Clipboard from "expo-clipboard";
import { useState, type ReactNode } from "react";
import { Linking, Platform, Pressable, Share, StyleSheet, View } from "react-native";
import { webUrl } from "../../lib/config";
import { formatGameTime } from "../../lib/time";
import type { GameDetail } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { T } from "../../ui/kit";
import { LineMark, XMark } from "../../ui/marks";
import { Sheet } from "../../ui/Sheet";
import { C } from "../../ui/theme";

/** Share the game: a row of round app icons, and below a line, copying the link. */
export function ShareSheet({ game, onClose }: { game: GameDetail; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const url = webUrl(`/games/${game.id}`);
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  const text = `${game.title}\n${when}\n${url}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  const post = `${game.title}\n${when}\n${hashtag}`;
  const body = encodeURIComponent(text);
  return (
    <Sheet title="共有" onClose={onClose}>
      <View style={s.targets}>
        <Target label="LINE" style={{ backgroundColor: "#06c755" }} onPress={() => Linking.openURL(`https://line.me/R/share?text=${body}`)}>
          <LineMark size={30} />
        </Target>
        <Target
          label="X"
          style={{ backgroundColor: "#000", borderWidth: 1, borderColor: C.input }}
          onPress={() => Linking.openURL(`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`)}
        >
          <XMark size={22} />
        </Target>
        <Target label="メール" style={{ backgroundColor: "#5b9cf5" }} onPress={() => Linking.openURL(`mailto:?subject=${encodeURIComponent(game.title)}&body=${body}`)}>
          <Icon name="mail" size={24} color="#fff" />
        </Target>
        {/* iOS reads the body after "&", Android after "?". */}
        <Target label="メッセージ" style={{ backgroundColor: "#34c759" }} onPress={() => Linking.openURL(Platform.OS === "ios" ? `sms:&body=${body}` : `sms:?body=${body}`)}>
          <Icon name="chat" size={24} color="#fff" />
        </Target>
        <Target label="その他" onPress={() => Share.share({ message: text })}>
          <Icon name="more" size={24} />
        </Target>
      </View>
      <View style={s.divider} />
      <Pressable
        onPress={() => Clipboard.setStringAsync(url).then(() => setCopied(true))}
        accessibilityRole="button"
        style={({ pressed }) => [s.copy, pressed && { opacity: 0.7 }]}
      >
        <View style={[s.icon, { width: 48, height: 48 }]}>
          <Icon name={copied ? "check" : "copy"} />
        </View>
        <T strong>{copied ? "リンクをコピーしました" : "リンクをコピー"}</T>
      </Pressable>
    </Sheet>
  );
}

function Target({ label, onPress, style, children }: { label: string; onPress: () => void; style?: object; children: ReactNode }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} style={({ pressed }) => [s.target, pressed && { opacity: 0.7 }]}>
      <View style={[s.icon, style]}>{children}</View>
      <T small color={C.text2} numberOfLines={1}>
        {label}
      </T>
    </Pressable>
  );
}

const s = StyleSheet.create({
  targets: { flexDirection: "row", justifyContent: "space-between", paddingTop: 2, paddingBottom: 4 },
  target: { flex: 1, alignItems: "center", gap: 8 },
  icon: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", backgroundColor: "#2e323c" },
  divider: { height: 1, backgroundColor: C.input, marginHorizontal: -20 },
  copy: { flexDirection: "row", alignItems: "center", gap: 16 },
});
