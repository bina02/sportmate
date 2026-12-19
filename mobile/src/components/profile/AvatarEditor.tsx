import { photoErrorMessage } from "../../api/errors";
import type { useProfilePhotos } from "../../hooks/useProfilePhotos";
import type { MyProfile } from "../../types/api";
import { Alert, Avatar, Btn2, Row, Stack, TextBtn } from "../../ui/kit";

type Mutation = ReturnType<typeof useProfilePhotos>["avatar"];

/** The profile picture with buttons to change or remove it. Saved right away. */
export function AvatarEditor({ user, avatar }: { user: MyProfile; avatar: Mutation }) {
  return (
    <Stack>
      <Row gap={16}>
        <Avatar person={user} size="lg" />
        <Stack gap={4} style={{ alignItems: "flex-start" }}>
          <Btn2
            small
            disabled={avatar.isPending}
            title={avatar.isPending ? "アップロード中…" : user.avatar_url ? "アイコンを変更" : "アイコン写真を選ぶ"}
            onPress={() => avatar.mutate("pick")}
          />
          {user.avatar_url && <TextBtn muted title="写真を削除" disabled={avatar.isPending} onPress={() => avatar.mutate(null)} />}
        </Stack>
      </Row>
      {avatar.isError && <Alert>{photoErrorMessage(avatar.error)}</Alert>}
    </Stack>
  );
}
