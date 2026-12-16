import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { coverErrorMessage } from "../../api/errors";
import { deleteCover, uploadCover } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import { ACCEPTED_IMAGE_TYPES, prepareImage } from "../../photoUpload";
import type { GameDetail } from "../../types/api";
import { Icon } from "../ui/Icon";
import { Sheet } from "../ui/Sheet";

/** The host changes the photo at the top of their game, or goes back to the sport's preset. */
export function CoverEditor({ game }: { game: GameDetail }) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const change = useMutation({
    // A file: upload it. null: back to the sport's picture.
    mutationFn: async (file: File | null) => {
      if (!file) return deleteCover(game.id);
      const { blob, name } = await prepareImage(file);
      return uploadCover(game.id, blob, name);
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(gameKey(game.id), updated);
      queryClient.invalidateQueries({ queryKey: ["games"] });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      setOpen(false);
    },
  });

  return (
    <>
      <button type="button" className="cover-edit" onClick={() => setOpen(true)}>
        <Icon name="camera" size={16} />
        カバーを変更
      </button>
      {open && (
        <Sheet
          title="カバー写真"
          onClose={() => {
            change.reset();
            setOpen(false);
          }}
        >
          <p className="muted">試合一覧と試合ページの上部に表示されます。JPEG・PNG・WebP、10MBまで。</p>
          <label className={change.isPending ? "btn disabled" : "btn"}>
            {change.isPending ? "保存中…" : "写真をアップロード"}
            <input
              type="file"
              accept={ACCEPTED_IMAGE_TYPES}
              className="visually-hidden"
              disabled={change.isPending}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = ""; // choosing the same file again still fires
                if (file) change.mutate(file);
              }}
            />
          </label>
          {game.cover_url && (
            <button type="button" className="btn2 block" disabled={change.isPending} onClick={() => change.mutate(null)}>
              種目の写真に戻す
            </button>
          )}
          {change.isError && (
            <p className="alert error" role="alert">
              {coverErrorMessage(change.error)}
            </p>
          )}
        </Sheet>
      )}
    </>
  );
}
