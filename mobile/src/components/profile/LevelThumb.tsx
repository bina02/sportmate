import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { StyleSheet, Text, View } from "react-native";
import { sportCover } from "../../lib/sportCover";
import { SPORT_PHOTOS } from "../../ui/sportPhotos";

/** A sport's small square picture beside its level (.level-thumb). */
export function LevelThumb({ code, name, size = 44 }: { code: string; name: string; size?: number }) {
  const cover = sportCover(code, name);
  const photo = cover.photo ? SPORT_PHOTOS[cover.photo] : undefined;
  return (
    <View style={{ width: size, height: size, borderRadius: 12, overflow: "hidden" }}>
      {photo ? (
        <Image source={photo} style={StyleSheet.absoluteFill} contentFit="cover" />
      ) : (
        <LinearGradient colors={cover.gradient} style={[StyleSheet.absoluteFill, { alignItems: "center", justifyContent: "center" }]}>
          <Text style={{ fontSize: size / 2 }}>{cover.emoji}</Text>
        </LinearGradient>
      )}
    </View>
  );
}
