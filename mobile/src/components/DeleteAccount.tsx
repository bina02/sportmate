import { useMutation, useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { ApiError } from "../api/client";
import { getLoginMethods } from "../api/oauth";
import { deleteMe } from "../api/users";
import { useAuth } from "../hooks/useAuth";
import { Alert, Btn2, Button, Field, Input, T, TextBtn } from "../ui/kit";
import { Sheet } from "../ui/Sheet";

// Typed by accounts made with LINE or Google and no password, in place of a password.
const CONFIRM_WORD = "退会する";

const NOTES = [
  "参加予定・キャンセル待ちの試合はすべてキャンセルされます。",
  "ホストをしている開催前の試合は中止になり、参加者に通知されます。",
  "プロフィール、友達、ブロック、LINE・Googleとの連携、通知の設定は削除されます。",
  "送ったメッセージと過去の試合の記録は「退会したユーザー」として残ります。",
  "退会は取り消せません。同じメールアドレスやLINE・Googleで、新しいアカウントとして登録し直すことはできます。",
];

/** The way out (退会), at the bottom of the settings screen. */
export function DeleteAccount() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <TextBtn danger title="退会する" style={{ alignSelf: "flex-start" }} onPress={() => setOpen(true)} />
      {open && <DeleteAccountSheet onClose={() => setOpen(false)} />}
    </>
  );
}

function DeleteAccountSheet({ onClose }: { onClose: () => void }) {
  const { logout } = useAuth();
  // Same key as the login methods on the edit screen, so it is usually cached already.
  const methods = useQuery({ queryKey: ["login-methods"], queryFn: getLoginMethods });
  const hasPassword = methods.data?.has_password;
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");

  const remove = useMutation({
    mutationFn: () => deleteMe(hasPassword ? password : null),
    onSuccess: () => {
      onClose();
      logout({ accountDeleted: true });
      router.replace("/login");
    },
  });

  const ready = hasPassword === undefined ? false : hasPassword ? password.length > 0 : typed.trim() === CONFIRM_WORD;
  const error =
    remove.error instanceof ApiError && remove.error.status === 403
      ? "パスワードが正しくありません。"
      : remove.error
        ? "退会できませんでした。時間をおいてもう一度お試しください。"
        : null;
  const submit = () => {
    if (ready && !remove.isPending) remove.mutate();
  };

  return (
    <Sheet title="退会する" onClose={onClose}>
      <View style={{ gap: 6 }}>
        {NOTES.map((n) => (
          <T key={n} muted>
            ・{n}
          </T>
        ))}
      </View>
      {hasPassword === true && (
        <Field label="確認のため、パスワードを入力してください">
          <Input secureTextEntry autoComplete="current-password" textContentType="password" value={password} onChangeText={setPassword} onSubmitEditing={submit} />
        </Field>
      )}
      {hasPassword === false && (
        <Field label={`確認のため「${CONFIRM_WORD}」と入力してください`}>
          <Input value={typed} onChangeText={setTyped} onSubmitEditing={submit} />
        </Field>
      )}
      {error && <Alert>{error}</Alert>}
      <Button variant="danger" title={remove.isPending ? "退会しています…" : "退会する"} disabled={!ready || remove.isPending} onPress={submit} />
      <Btn2 block title="やめる" onPress={onClose} />
    </Sheet>
  );
}
