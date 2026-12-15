import { useMutation, useQueryClient } from "@tanstack/react-query";
import { addProfilePhoto, deleteAvatar, deleteProfilePhoto, uploadAvatar } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import { prepareImage } from "../photoUpload";
import type { MyProfile } from "../types/api";

/**
 * The avatar and the photos with the self-introduction. Each change is saved as soon as
 * it is made, apart from the 保存する button of the text fields.
 */
export function useProfilePhotos() {
  const queryClient = useQueryClient();
  const onSuccess = (me: MyProfile) => {
    queryClient.setQueryData(ME_KEY, me);
    // Other screens that show this player (their profile page, member lists).
    queryClient.invalidateQueries({ queryKey: ["user", me.id] });
  };

  const avatar = useMutation({
    mutationFn: async (file: File | null) => {
      if (!file) return deleteAvatar();
      const { blob, name } = await prepareImage(file);
      return uploadAvatar(blob, name);
    },
    onSuccess,
  });

  const addPhoto = useMutation({
    mutationFn: async (file: File) => {
      const { blob, name } = await prepareImage(file);
      return addProfilePhoto(blob, name);
    },
    onSuccess,
  });

  const removePhoto = useMutation({ mutationFn: deleteProfilePhoto, onSuccess });

  return { avatar, addPhoto, removePhoto };
}
