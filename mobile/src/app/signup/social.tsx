import { router, useLocalSearchParams, Redirect } from "expo-router";
import { useState } from "react";
import { ApiError } from "../../api/client";
import { errorMessage, isHandleTaken } from "../../api/errors";
import { socialSignup } from "../../api/oauth";
import { PROVIDER_LABELS } from "../../auth/socialFlow";
import { HandleField } from "../../components/profile/HandleField";
import { useAuth } from "../../hooks/useAuth";
import { useReferenceData } from "../../hooks/useReferenceData";
import type { AuthProviderName } from "../../types/api";
import { BirthDateField } from "../../ui/BirthDateField";
import { Alert, Button, Field, Input, Select, Stack } from "../../ui/kit";
import { Screen } from "../../ui/Screen";

type SignupParams = { provider: AuthProviderName; signup_token: string; email?: string; nickname?: string };

/**
 * Second half of signing up with LINE/Google: the provider proved who the user is, and
 * this form asks for what it does not tell us (birth date for the age check) or what the
 * user may want to change (the nickname, prefilled from the provider's name).
 */
export default function SocialSignupScreen() {
  const params = useLocalSearchParams<SignupParams>();
  if (!params.signup_token) return <Redirect href="/login" />;
  return <SocialSignupForm pending={params} />;
}

function SocialSignupForm({ pending }: { pending: SignupParams }) {
  const { acceptSession } = useAuth();
  const { areas } = useReferenceData();
  const [form, setForm] = useState({ nickname: pending.nickname ?? "", handle: "", birth_date: "", home_area: "" });
  const [error, setError] = useState<string | null>(null);
  // The ID the server refused because someone took it first.
  const [takenHandle, setTakenHandle] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const set = (changes: Partial<typeof form>) => setForm((f) => ({ ...f, ...changes }));
  const complete = form.nickname.trim() !== "" && form.handle.length >= 3 && form.birth_date !== "";

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const session = await socialSignup({ ...form, home_area: form.home_area || null, signup_token: pending.signup_token });
      acceptSession(session);
      // Next: the sports they are into, then a short profile, then the practice game.
      router.replace("/welcome/sports");
    } catch (err) {
      if (isHandleTaken(err)) setTakenHandle(form.handle);
      else if (err instanceof ApiError && err.status === 400) setError("登録の有効期限(30分)が切れました。ログイン画面からもう一度お試しください。");
      else if (err instanceof ApiError && err.status === 409) setError("このアカウントはすでに登録されています。ログイン画面からログインしてください。");
      else setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Screen title="プロフィールを入力" back="/login" bodyStyle={{ paddingHorizontal: 28, paddingTop: 32 }}>
      <Stack gap={16}>
        <Alert tone="info">
          {PROVIDER_LABELS[pending.provider]}アカウントで登録します。
          {pending.email ? `メールアドレス: ${pending.email}` : ""}
        </Alert>
        <Field label="ニックネーム">
          <Input maxLength={50} value={form.nickname} onChangeText={(nickname) => set({ nickname })} />
        </Field>
        <HandleField value={form.handle} onChange={(handle) => set({ handle })} taken={takenHandle === form.handle} />
        <Field label="生年月日(公開されません)" hint="13歳以上の方が登録できます。">
          <BirthDateField value={form.birth_date} onChange={(birth_date) => set({ birth_date })} />
        </Field>
        <Field label="活動エリア(任意)">
          <Select
            value={form.home_area}
            placeholder="選択しない"
            title="活動エリア"
            options={[{ value: "", label: "選択しない" }, ...areas.map((a) => ({ value: a, label: a }))]}
            onChange={(home_area) => set({ home_area })}
          />
        </Field>
        {error && <Alert>{error}</Alert>}
        <Button title={submitting ? "登録中…" : "登録してはじめる"} disabled={submitting || !complete} onPress={submit} />
      </Stack>
    </Screen>
  );
}
