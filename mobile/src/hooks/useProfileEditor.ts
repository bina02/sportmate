import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { replaceMySports, updateMe } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import type { MyProfile, SkillLevel } from "../types/api";

export type ProfileDraft = {
  nickname: string;
  handle: string;
  bio: string;
  home_area: string;
  /** sport code -> level; a sport missing from the map is not played */
  sports: Record<string, SkillLevel>;
};

const toDraft = (user: MyProfile): ProfileDraft => ({
  nickname: user.nickname,
  handle: user.handle,
  bio: user.bio ?? "",
  home_area: user.home_area ?? "",
  sports: Object.fromEntries(user.sports.map((s) => [s.sport, s.skill_level])),
});

export function useProfileEditor(user: MyProfile) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState(() => toDraft(user));

  const save = useMutation({
    // Two endpoints: profile fields are a partial update (PATCH), the sport list is
    // replaced as a whole (PUT). The second response carries both changes.
    mutationFn: async (d: ProfileDraft) => {
      await updateMe({
        nickname: d.nickname,
        handle: d.handle,
        bio: d.bio || null,
        home_area: d.home_area || null,
      });
      return replaceMySports(Object.entries(d.sports).map(([sport, skill_level]) => ({ sport, skill_level })));
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(ME_KEY, updated);
      setDraft(toDraft(updated));
    },
  });

  const update = (changes: Partial<ProfileDraft>) => {
    save.reset();
    setDraft((d) => ({ ...d, ...changes }));
  };

  const setSportLevel = (code: string, level: SkillLevel | null) => {
    const sports = { ...draft.sports };
    if (level) sports[code] = level;
    else delete sports[code];
    update({ sports });
  };

  return {
    draft,
    update,
    setSportLevel,
    save: (options?: { onSuccess?: () => void }) => save.mutate(draft, options),
    saving: save,
  };
}
