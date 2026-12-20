import { Image } from "expo-image";
import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { errorMessage, photoErrorMessage } from "../../api/errors";
import { LevelThumb } from "../../components/profile/LevelThumb";
import { signedIn } from "../../components/RequireAuth";
import { StepsBar } from "../../components/welcome/StepsBar";
import { useAuth } from "../../hooks/useAuth";
import { useProfileEditor } from "../../hooks/useProfileEditor";
import { useProfilePhotos } from "../../hooks/useProfilePhotos";
import { useReferenceData } from "../../hooks/useReferenceData";
import { mediaUrl } from "../../lib/config";
import { SKILL_LEVEL_LABELS } from "../../lib/labels";
import { startPractice } from "../../lib/tutorial";
import type { MyProfile, SkillLevel } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { Alert, Button, Field, Input, Segmented, Select, T, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { C } from "../../ui/theme";

const BIO_MAX = 200;
const LEVELS = (Object.keys(SKILL_LEVEL_LABELS) as SkillLevel[]).map((value) => ({ value, label: SKILL_LEVEL_LABELS[value] }));

export default signedIn(function WelcomeProfileScreen() {
  const { user } = useAuth();
  return user ? <ProfileForm user={user} /> : null;
});

const FieldHead = ({ label, note }: { label: string; note: string }) => (
  <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "baseline" }}>
    <T style={{ fontSize: 14, fontWeight: "800" }}>{label}</T>
    <T muted small>
      {note}
    </T>
  </View>
);

/** Second step after signing up: picture, name, area, a few words and a level per sport. */
function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSportLevel, saving } = useProfileEditor(user);
  const { avatar } = useProfilePhotos();
  const names = new Map(sports.map((s) => [s.code, s.name]));
  const picked = Object.keys(draft.sports);
  const nicknameOk = draft.nickname.trim() !== "";
  const photo = mediaUrl(user.avatar_url);

  // New players get the practice game on home, whether they filled this in or not.
  const finish = () => {
    startPractice();
    router.dismissAll();
    router.replace("/");
  };

  return (
    <Screen
      bare
      title=""
      below={<StepsBar step={2} />}
      bodyStyle={{ gap: 14, paddingTop: 22 }}
      footer={
        <>
          {saving.isError && <Alert>{errorMessage(saving.error)}</Alert>}
          <Button
            title={!nicknameOk ? "ニックネームを入力してください" : saving.isPending ? "保存中…" : "はじめる"}
            disabled={!nicknameOk || saving.isPending}
            onPress={() => saving.mutate({ ...draft, nickname: draft.nickname.trim() }, { onSuccess: finish })}
          />
          <TextBtn title="あとで入力する" muted style={{ alignSelf: "center" }} onPress={finish} />
        </>
      }
    >
      <T style={{ fontSize: 26, fontWeight: "900", lineHeight: 36 }}>{"あなたのことを\n教えてください"}</T>
      <T muted small>
        プロフィールは試合のホストや参加者に表示されます。
      </T>

      <Pressable
        style={[s.pick, photo && { borderStyle: "solid", borderWidth: 3, borderColor: C.primary }]}
        onPress={() => avatar.mutate("pick")}
        disabled={avatar.isPending}
        accessibilityLabel={photo ? "アイコンを変更" : "アイコン写真を選ぶ"}
      >
        {photo ? <Image source={{ uri: photo }} style={{ width: "100%", height: "100%", borderRadius: 56 }} /> : <Icon name="user" size={40} color={C.muted} />}
        <View style={s.plus}>
          <Icon name="plus" size={18} color="#fff" />
        </View>
      </Pressable>
      {avatar.isPending && (
        <T muted small center>
          アップロード中…
        </T>
      )}
      {avatar.isError && <Alert>{photoErrorMessage(avatar.error)}</Alert>}

      <Field label={<FieldHead label="ニックネーム" note="必須" />}>
        <Input maxLength={50} placeholder="ニックネーム" value={draft.nickname} onChangeText={(nickname) => update({ nickname })} />
      </Field>
      <Field label={<FieldHead label="エリア" note="任意" />}>
        <Select
          value={draft.home_area}
          placeholder="よく行くエリアを選ぶ"
          title="エリア"
          left={<Icon name="pin" size={18} color={C.text2} />}
          options={[{ value: "", label: "選択しない" }, ...areas.map((a) => ({ value: a, label: a }))]}
          onChange={(home_area) => update({ home_area })}
        />
      </Field>
      <Field label={<FieldHead label="自己紹介" note="任意" />}>
        <View>
          <Input
            multiline
            maxLength={BIO_MAX}
            style={{ paddingBottom: 28, minHeight: 110 }}
            placeholder="例:週末によくフットサルしてます。初心者の方も気軽に誘ってください!"
            value={draft.bio}
            onChangeText={(bio) => update({ bio })}
          />
          <Text style={s.counter}>
            {draft.bio.length} / {BIO_MAX}
          </Text>
        </View>
      </Field>

      {picked.length > 0 && (
        <View>
          <FieldHead label="種目ごとのレベル" note="あとから変更可" />
          {picked.map((code) => (
            <View key={code} style={s.levelRow}>
              <LevelThumb code={code} name={names.get(code) ?? code} />
              <T strong style={{ flex: 1 }} numberOfLines={1}>
                {names.get(code) ?? code}
              </T>
              <Segmented small options={LEVELS} value={draft.sports[code]} onChange={(lv) => setSportLevel(code, lv)} />
            </View>
          ))}
        </View>
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  pick: {
    alignSelf: "center",
    width: 112,
    height: 112,
    borderRadius: 56,
    marginVertical: 6,
    borderWidth: 2,
    borderStyle: "dashed",
    borderColor: C.line,
    backgroundColor: C.surface,
    alignItems: "center",
    justifyContent: "center",
  },
  plus: { position: "absolute", right: -2, bottom: 2, width: 34, height: 34, borderRadius: 17, backgroundColor: C.primary, borderWidth: 3, borderColor: C.bg, alignItems: "center", justifyContent: "center" },
  counter: { position: "absolute", right: 14, bottom: 10, fontSize: 12, color: C.muted },
  levelRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.line },
});
