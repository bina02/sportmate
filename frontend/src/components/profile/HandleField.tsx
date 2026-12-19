import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { checkHandle } from "../../api/users";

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
 * not find out only after sending the form. `current` is the user's own ID, which is
 * theirs to keep.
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

  let hint = <span className="hint">友達があなたを探すときのIDです。半角の英小文字・数字・_(アンダーバー)で3〜20文字。あとから変更できます。</span>;
  if (taken || answer?.available === false) {
    hint = (
      <span className="hint danger" role="status">
        このIDは使えません。別のIDをお試しください。
      </span>
    );
  } else if (answer?.available) {
    hint = (
      <span className="hint success" role="status">
        このIDは使えます。
      </span>
    );
  }

  return (
    <label className="field">
      ユーザーID
      <span className="handle-input">
        <span aria-hidden="true">@</span>
        <input
          className="input"
          required
          minLength={HANDLE_MIN}
          maxLength={HANDLE_MAX}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          placeholder="sportmate_taro"
          value={value}
          onChange={(e) => onChange(cleanHandle(e.target.value))}
        />
      </span>
      {hint}
    </label>
  );
}
