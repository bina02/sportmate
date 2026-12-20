import { useMutation, useQueryClient } from "@tanstack/react-query";
import { deleteAvatar, uploadAvatar } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import { pickImage } from "../lib/photoUpload";
import type { MyProfile } from "../types/api";

/**
 * The avatar. Each change is saved as soon as it is made, apart from the 保存する button
 * of the text fields.
 */
export function useProfilePhotos() {
  const queryClient = useQueryClient();
  const onSuccess = (me: MyProfile | null) => {
    if (!me) return; // the picker was closed without a photo
    queryClient.setQueryData(ME_KEY, me);
    // Other screens that show this player (their profile page, member lists).
    queryClient.invalidateQueries({ queryKey: ["user", me.id] });
  };

  const avatar = useMutation({
    /** "pick": choose a photo from the library and upload it; null: remove the picture. */
    mutationFn: async (choice: "pick" | null): Promise<MyProfile | null> => {
      if (choice === null) return deleteAvatar();
      const file = await pickImage({ square: true });
      return file ? uploadAvatar(file) : null;
    },
    onSuccess,
  });

  return { avatar };
}
