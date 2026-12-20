import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { SKILL_LEVEL_LABELS } from "../../lib/labels";
import type { SkillLevel, Sport } from "../../types/api";
import { Btn2, Card, IconButton, Input, Row, Select, Stack, T, TextBtn } from "../../ui/kit";
import { C } from "../../ui/theme";
import { normalize } from "../game/SportPicker";

type Props = {
  /** Every sport a profile can list (not その他). */
  sports: Sport[];
  /** sport code -> level */
  value: Record<string, SkillLevel>;
  onChange: (code: string, level: SkillLevel | null) => void;
};

const LEVELS = (Object.entries(SKILL_LEVEL_LABELS) as [SkillLevel, string][]).map(([value, label]) => ({ value, label }));

/** The sports the player has chosen, each with a level; more are added by search. */
export function SportLevelsEditor({ sports, value, onChange }: Props) {
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");

  const chosen = sports.filter((s) => s.code in value);
  const q = normalize(query);
  const addable = sports.filter((s) => !(s.code in value) && (!q || normalize(s.name).includes(q) || s.code.includes(q)));

  const add = (code: string) => {
    onChange(code, "BEGINNER");
    setAdding(false);
    setQuery("");
  };

  return (
    <Stack>
      {chosen.length > 0 && (
        <Card gap={4}>
          {chosen.map((s) => (
            <Row key={s.code} between>
              <T style={{ fontSize: 15, flex: 1 }}>{s.name}</T>
              <Row gap={4}>
                <View style={{ width: 130 }}>
                  <Select compact title={`${s.name}のレベル`} value={value[s.code]} options={LEVELS} onChange={(level) => onChange(s.code, level)} />
                </View>
                <IconButton name="close" size={36} color={C.muted} label={`${s.name}を外す`} onPress={() => onChange(s.code, null)} />
              </Row>
            </Row>
          ))}
        </Card>
      )}

      {adding ? (
        <Card>
          <Input
            accessibilityLabel="種目を検索"
            autoFocus
            maxLength={30}
            placeholder="種目を検索(例: フットサル)"
            value={query}
            onChangeText={setQuery}
            returnKeyType="search"
          />
          <View style={s.results}>
            {addable.map((sp) => (
              <Pressable key={sp.code} style={({ pressed }) => [s.result, pressed && { backgroundColor: C.elevated }]} onPress={() => add(sp.code)}>
                <Text style={{ color: C.text, fontSize: 15 }}>{sp.name}</Text>
              </Pressable>
            ))}
            {addable.length === 0 && <T muted style={{ padding: 10 }}>見つかりませんでした</T>}
          </View>
          <TextBtn muted title="閉じる" style={{ alignSelf: "flex-start" }} onPress={() => setAdding(false)} />
        </Card>
      ) : (
        <Btn2 block title="+ 種目を追加" onPress={() => setAdding(true)} />
      )}
    </Stack>
  );
}

const s = StyleSheet.create({
  results: { maxHeight: 260, overflow: "hidden" },
  result: { paddingVertical: 10, paddingHorizontal: 10, borderRadius: 10 },
});
