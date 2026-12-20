import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { checkHandle } from "../../api/users";
import { Field, Input } from "../../ui/kit";
import { C } from "../../ui/theme";

export const HANDLE_MIN = 3;
export const HANDLE_MAX = 20;

/** What the API stores: lowercase letters, digits and `_`, without the leading @. */
export const cleanHandle = (typed: string) =>
  typed
    .toLowerCase()
    .replace(/[^a-z0-9_]/g, "")
    .slice(0, HANDLE_MAX);

export const isHandle = (value: string) => value.length >= HANDLE_MIN && value.length <= HANDLE_MAX;

function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

/**
 * The ID friends search for. Says whether it is free while the user types, so they do
 * not find out only after sending the form. `current` is the user's own ID.
 */
export function HandleField({
  value,
  onChange,
  current,
  taken,
}: {
  value: string;
  onChange: (value: string) => void;
  current?: string;
  /** The server refused this value as taken (someone got it first). */
  taken?: boolean;
}) {
  const settled = useSettled(value, 350);
  const check = useQuery({
    queryKey: ["handle-available", settled],
    queryFn: () => checkHandle(settled),
    enabled: isHandle(settled) && settled !== current,
    staleTime: 10_000,
  });
  const answer = settled === value && value !== current ? check.data : undefined;

  let hint = "友達があなたを探すときのIDです。半角の英小文字・数字・_(アンダーバー)で3〜20文字。あとから変更できます。";
  let tone: "success" | "danger" | undefined;
  if (taken || answer?.available === false) {
    hint = "このIDは使えません。別のIDをお試しください。";
    tone = "danger";
  } else if (answer?.available) {
    hint = "このIDは使えます。";
    tone = "success";
  }

  return (
    <Field label="ユーザーID" hint={hint} hintTone={tone}>
      <View style={{ justifyContent: "center" }}>
        <Text style={{ position: "absolute", left: 14, color: C.muted, fontSize: 16, zIndex: 1 }}>@</Text>
        <Input
          style={{ paddingLeft: 32 }}
          maxLength={HANDLE_MAX}
          autoCapitalize="none"
          autoCorrect={false}
          spellCheck={false}
          placeholder="sportmate_taro"
          value={value}
          onChangeText={(t) => onChange(cleanHandle(t))}
        />
      </View>
    </Field>
  );
}
