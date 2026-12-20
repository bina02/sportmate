import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { OTHER_SPORT } from "../../hooks/useReferenceData";
import { sportEmoji } from "../../lib/sportCover";
import type { Sport } from "../../types/api";
import { Card, Chip, Chips, Input, T } from "../../ui/kit";
import { C } from "../../ui/theme";

/** Hiragana to katakana, so "ぴっく" finds ピックルボール. */
export const normalize = (s: string) =>
  s
    .trim()
    .toLowerCase()
    .replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));

/** The search over every sport behind その他. `free`: offer the typed name as a new sport. */
function SportSearch({
  items,
  value,
  onChoose,
  free,
}: {
  items: { code: string; label: string }[];
  value: string;
  onChoose: (code: string, name?: string) => void;
  free?: boolean;
}) {
  const [query, setQuery] = useState("");
  const q = normalize(query);
  const matches = q ? items.filter((s) => normalize(s.label).includes(q) || s.code.includes(q)) : items;
  const exact = items.some((s) => normalize(s.label) === q);
  return (
    <Card style={{ padding: 12, gap: 8 }}>
      <Input autoFocus maxLength={30} placeholder="種目を検索(例: ピックルボール)" value={query} onChangeText={setQuery} accessibilityLabel="種目を検索" returnKeyType="search" />
      <ScrollView style={{ maxHeight: 220 }} nestedScrollEnabled keyboardShouldPersistTaps="handled">
        {matches.map((s) => (
          <Pressable key={s.code} style={s_.result} onPress={() => onChoose(s.code)}>
            <Text style={[s_.resultText, value === s.code && { color: C.primaryStrong, fontWeight: "600" }]}>{s.label}</Text>
          </Pressable>
        ))}
        {free && q && !exact && (
          <Pressable style={s_.result} onPress={() => onChoose(OTHER_SPORT, query.trim())}>
            <Text style={[s_.resultText, { color: C.primaryStrong }]}>「{query.trim()}」で作成</Text>
          </Pressable>
        )}
        {!free && matches.length === 0 && (
          <T muted style={{ paddingVertical: 8 }}>
            該当する種目がありません
          </T>
        )}
      </ScrollView>
    </Card>
  );
}

/**
 * The popular sports as tiles; その他 opens a search over every sport, and a sport
 * that is not listed can be typed in as is. (Game form.)
 */
export function SportPicker({
  sports,
  value,
  customName,
  onSelect,
}: {
  sports: Sport[];
  value: string;
  customName: string;
  onSelect: (code: string, customName?: string) => void;
}) {
  const [searching, setSearching] = useState(false);
  const featured = sports.filter((s) => s.featured);
  const listed = sports.filter((s) => s.code !== OTHER_SPORT);
  const chosen = sports.find((s) => s.code === value);
  const searchedLabel = value === OTHER_SPORT ? customName : chosen && !chosen.featured ? chosen.name : "";

  const choose = (code: string, name?: string) => {
    onSelect(code, name);
    setSearching(false);
  };

  const tile = (key: string, emoji: string, name: string, on: boolean, onPress: () => void) => (
    <Pressable key={key} style={[s_.tile, on && { borderColor: C.primary, backgroundColor: C.primarySoft }]} onPress={onPress} accessibilityRole="button" accessibilityState={{ selected: on }}>
      <Text style={{ fontSize: 24 }}>{emoji}</Text>
      <Text style={[s_.tileName, on && { color: "#fff" }, name.length > 6 && { fontSize: 10 }]} numberOfLines={name.length > 9 ? 2 : 1} adjustsFontSizeToFit>
        {name}
      </Text>
    </Pressable>
  );

  return (
    <View style={{ gap: 8 }}>
      <View style={s_.tiles}>
        {featured.map((s) => tile(s.code, sportEmoji(s.code), s.name, value === s.code, () => choose(s.code)))}
        {searchedLabel ? tile("searched", sportEmoji(value), searchedLabel, true, () => setSearching(true)) : null}
        {tile("other", "＋", "その他", searching, () => setSearching(!searching))}
      </View>
      {searching && <SportSearch items={listed.map((s) => ({ code: s.code, label: s.name }))} value={value} onChoose={choose} free />}
    </View>
  );
}

/**
 * The sport chips on さがす: すべて and the featured sports, and その他, which opens a
 * search over every other sport.
 */
export function SportFilter({ sports, value, onSelect }: { sports: Sport[]; value: string; onSelect: (code: string) => void }) {
  const [searching, setSearching] = useState(false);
  const featured = sports.filter((s) => s.featured);
  const chosen = sports.find((s) => s.code === value);
  const searched = chosen && !chosen.featured ? chosen : undefined;
  // Games whose host typed their own sport are filed under "other".
  const label = (s: Sport) => (s.code === OTHER_SPORT ? "その他の種目" : s.name);

  const choose = (code: string) => {
    onSelect(code);
    setSearching(false);
  };

  return (
    <>
      <Chips>
        <Chip label="すべて" on={value === ""} onPress={() => choose("")} />
        {featured.map((s) => (
          <Chip key={s.code} label={s.name} on={value === s.code} onPress={() => choose(s.code)} />
        ))}
        {searched && <Chip label={label(searched)} on onPress={() => setSearching(true)} />}
        <Chip label={`その他 ${searching ? "▴" : "▾"}`} onPress={() => setSearching(!searching)} />
      </Chips>
      {searching && <SportSearch items={sports.filter((s) => !s.featured).map((s) => ({ code: s.code, label: label(s) }))} value={value} onChoose={choose} />}
    </>
  );
}

const s_ = StyleSheet.create({
  tiles: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  tile: {
    width: "23%",
    flexGrow: 1,
    maxWidth: "24%",
    minHeight: 74,
    borderRadius: 14,
    borderWidth: 1.5,
    borderColor: C.line,
    backgroundColor: C.surfaceSoft,
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    paddingVertical: 6,
    paddingHorizontal: 2,
  },
  tileName: { fontSize: 11, fontWeight: "700", color: C.text2, textAlign: "center" },
  result: { minHeight: 44, justifyContent: "center", paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  resultText: { fontSize: 15, color: C.text },
});
