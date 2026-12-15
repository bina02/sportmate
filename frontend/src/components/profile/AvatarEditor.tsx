import { photoErrorMessage } from "../../api/errors";
import type { useProfilePhotos } from "../../hooks/useProfilePhotos";
import { ACCEPTED_IMAGE_TYPES } from "../../photoUpload";
import type { MyProfile } from "../../types/api";
import { Avatar } from "../ui/Avatar";

type Mutation = ReturnType<typeof useProfilePhotos>["avatar"];

/** The profile picture with buttons to change or remove it. Saved right away. */
export function AvatarEditor({ user, avatar }: { user: MyProfile; avatar: Mutation }) {
  return (
    <div className="stack">
      <div className="row avatar-editor">
        <Avatar person={user} size="lg" />
        <div className="stack tight">
          <label className={avatar.isPending ? "btn2 small disabled" : "btn2 small"}>
            {avatar.isPending ? "アップロード中…" : user.avatar_url ? "アイコンを変更" : "アイコン写真を選ぶ"}
            <input
              type="file"
              accept={ACCEPTED_IMAGE_TYPES}
              className="visually-hidden"
              disabled={avatar.isPending}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = ""; // choosing the same file again still fires
                if (file) avatar.mutate(file);
              }}
            />
          </label>
          {user.avatar_url && (
            <button type="button" className="text-btn muted self-start" disabled={avatar.isPending} onClick={() => avatar.mutate(null)}>
              写真を削除
            </button>
          )}
        </div>
      </div>
      {avatar.isError && (
        <p className="alert error" role="alert">
          {photoErrorMessage(avatar.error)}
        </p>
      )}
    </div>
  );
}
