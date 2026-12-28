import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import type { ReactNode } from "react";
import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Circle, Defs, Pattern, Rect } from "react-native-svg";
import { mediaUrl } from "../lib/config";
import { sportCover } from "../lib/sportCover";
import { SPORT_PHOTOS } from "./sportPhotos";
import { C } from "./theme";

type Props = {
  sport: { code: string; name: string };
  /** The game's id: picks which of the sport's preset photos it shows, the same one on every screen. */
  seed?: number;
  /** The host's own photo, shown in place of the sport's preset picture. */
  photo?: string | null;
  /** thumb: a small square; chat: the chat list row; card: a big card; hero: the top of the game page; title: the chat title */
  variant: "thumb" | "chat" | "card" | "hero" | "title" | "fill";
  /** Darken the bottom so white text on it reads (cards and the hero). */
  shade?: boolean;
  children?: ReactNode;
  style?: StyleProp<ViewStyle>;
};

const SIZES: Record<Props["variant"], ViewStyle> = {
  thumb: { width: 84, height: 84, borderRadius: 14 },
  chat: { width: 54, height: 54, borderRadius: 16 },
  title: { width: 32, height: 32, borderRadius: 8 },
  card: { width: "100%", height: "100%", borderRadius: 22 },
  hero: { height: 190 },
  fill: { width: "100%", height: "100%" },
};

/**
 * A game's picture: the host's photo when they uploaded one, else the sport's preset photo,
 * else a colored cover with its name for sports without one.
 */
export function SportCover({ sport, seed, photo, variant, shade, children, style }: Props) {
  const c = sportCover(sport.code, sport.name, seed);
  const source = photo ? { uri: mediaUrl(photo)! } : c.photo && SPORT_PHOTOS[c.photo] ? SPORT_PHOTOS[c.photo] : null;
  const small = variant === "thumb" || variant === "chat" || variant === "title";
  const emojiSize = variant === "title" ? 20 : variant === "chat" ? 30 : variant === "thumb" ? 46 : 120;
  const shadeOn = shade ?? (variant === "card" || variant === "hero");
  return (
    <View style={[s.cover, SIZES[variant], style]}>
      {source ? (
        <Image source={source} style={StyleSheet.absoluteFill} contentFit="cover" transition={150} />
      ) : (
        <>
          <LinearGradient colors={c.gradient} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={StyleSheet.absoluteFill} />
          <Svg style={StyleSheet.absoluteFill}>
            <Defs>
              <Pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse">
                <Circle cx="8" cy="8" r="1.5" fill="rgba(255,255,255,0.13)" />
              </Pattern>
            </Defs>
            <Rect width="100%" height="100%" fill="url(#dots)" />
          </Svg>
          <Text
            style={{
              position: "absolute",
              right: small ? -6 : -10,
              top: small ? -2 : -8,
              fontSize: emojiSize,
              lineHeight: emojiSize * 1.15,
              transform: [{ rotate: "-12deg" }],
            }}
          >
            {c.emoji}
          </Text>
          {!small && <Text style={s.name}>{c.label}</Text>}
        </>
      )}
      {shadeOn && (
        <LinearGradient
          colors={variant === "hero" ? ["rgba(0,0,0,0.2)", "rgba(0,0,0,0)", "rgba(11,13,17,0.35)", C.bg] : ["rgba(0,0,0,0.05)", "rgba(0,0,0,0.88)"]}
          locations={variant === "hero" ? [0, 0.3, 0.6, 1] : [0.25, 1]}
          style={StyleSheet.absoluteFill}
          pointerEvents="none"
        />
      )}
      {children}
    </View>
  );
}

const s = StyleSheet.create({
  cover: { position: "relative", overflow: "hidden", backgroundColor: C.surfaceSoft },
  name: { position: "absolute", left: 16, top: 14, fontSize: 28, fontWeight: "900", color: "#fff" },
});
