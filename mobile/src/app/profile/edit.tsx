import { View } from "react-native";
import { errorMessage, isHandleTaken } from "../../api/errors";
import { AvatarEditor } from "../../components/profile/AvatarEditor";
import { HandleField } from "../../components/profile/HandleField";
import { LoginMethods } from "../../components/profile/LoginMethods";
import { SportLevelsEditor } from "../../components/profile/SportLevelsEditor";
import { signedIn } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { useProfileEditor } from "../../hooks/useProfileEditor";
import { useProfilePhotos } from "../../hooks/useProfilePhotos";
import { isProfileSport, useReferenceData } from "../../hooks/useReferenceData";
import { AGE_GROUP_LABELS } from "../../lib/labels";
import type { MyProfile } from "../../types/api";
import { Alert, Button, Field, Input, Select, T } from "../../ui/kit";
import { leave, Screen } from "../../ui/Screen";
import { C } from "../../ui/theme";

export default signedIn(function ProfileEditScreen() {
  const { user } = useAuth();
  // RequireAuth renders this screen only once the user is loaded.
  return user ? <ProfileForm user={user} /> : null;
});

function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSportLevel, save, saving } = useProfileEditor(user);
  const photos = useProfilePhotos();
  const playable = sports.filter((s) => isProfileSport(s.code));
  const areaOptions = [{ value: "", label: "選択しない" }, ...areas.map((a) => ({ value: a, label: a }))];

  const onSubmit = () => {
    if (!draft.nickname.trim() || saving.isPending) return;
    // After a successful save, return to the screen that opened this one.
    save({ onSuccess: () => leave("/profile") });
  };

  return (
    <Screen
      title="プロフィール編集"
      back="/profile"
      footer={<Button title={saving.isPending ? "保存中…" : "保存する"} disabled={saving.isPending || !draft.nickname.trim()} onPress={onSubmit} />}
      bodyStyle={{ gap: 18 }}
    >
      <AvatarEditor user={user} avatar={photos.avatar} />
      {user.email && <T muted>{user.email}(公開されません)</T>}
      <Field label="ニックネーム">
        <Input maxLength={50} value={draft.nickname} onChangeText={(nickname) => update({ nickname })} />
      </Field>
      <HandleField value={draft.handle} onChange={(handle) => update({ handle })} current={user.handle} taken={isHandleTaken(saving.error)} />
      <Field label="自己紹介">
        <Input multiline maxLength={500} placeholder="例: 週末のフットサルが中心です。初心者も歓迎!" value={draft.bio} onChangeText={(bio) => update({ bio })} />
      </Field>
      <View style={{ flexDirection: "row", gap: 12 }}>
        <View style={{ flex: 1 }}>
          <Field label="区分" hint="生年月日から自動で決まります(毎年4月に更新)">
            <T style={{ fontSize: 16, paddingVertical: 12, color: C.text }}>{AGE_GROUP_LABELS[user.age_group]}</T>
          </Field>
        </View>
        <View style={{ flex: 1 }}>
          <Field label="活動エリア">
            <Select title="活動エリア" value={draft.home_area} options={areaOptions} onChange={(home_area) => update({ home_area })} />
          </Field>
        </View>
      </View>

      <Field label="種目とレベル">
        <SportLevelsEditor sports={playable} value={draft.sports} onChange={setSportLevel} />
      </Field>

      <LoginMethods />

      {saving.isError && !isHandleTaken(saving.error) && <Alert>{errorMessage(saving.error)}</Alert>}
    </Screen>
  );
}
