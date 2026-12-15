import { photoErrorMessage } from "../../api/errors";
import type { useProfilePhotos } from "../../hooks/useProfilePhotos";
import { ACCEPTED_IMAGE_TYPES } from "../../photoUpload";
import type { ProfilePhoto } from "../../types/api";
import { Icon } from "../ui/Icon";

export const MAX_PROFILE_PHOTOS = 6;

type Props = Pick<ReturnType<typeof useProfilePhotos>, "addPhoto" | "removePhoto"> & { photos: ProfilePhoto[] };

/** Photos for the self-introduction: add up to six, remove any. Saved right away. */
export function PhotosEditor({ photos, addPhoto, removePhoto }: Props) {
  const busy = addPhoto.isPending || removePhoto.isPending;
  const error = addPhoto.error ?? removePhoto.error;

  return (
    <div className="stack">
      <ul className="photo-grid">
        {photos.map((p, i) => (
          <li key={p.id}>
            <img src={p.url} alt="" />
            <button
              type="button"
              className="photo-remove"
              aria-label={`写真${i + 1}を削除`}
              disabled={busy}
              onClick={() => removePhoto.mutate(p.id)}
            >
              <Icon name="close" size={16} />
            </button>
          </li>
        ))}
        {photos.length < MAX_PROFILE_PHOTOS && (
          <li>
            <label className={busy ? "photo-add disabled" : "photo-add"}>
              <Icon name="plus" />
              <span>{addPhoto.isPending ? "アップロード中…" : "写真を追加"}</span>
              <input
                type="file"
                accept={ACCEPTED_IMAGE_TYPES}
                className="visually-hidden"
                disabled={busy}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) addPhoto.mutate(file);
                }}
              />
            </label>
          </li>
        )}
      </ul>
      <span className="hint">
        プレー中の写真などを{MAX_PROFILE_PHOTOS}枚まで。位置情報などの撮影データは削除して保存されます。
      </span>
      {error && (
        <p className="alert error" role="alert">
          {photoErrorMessage(error)}
        </p>
      )}
    </div>
  );
}
