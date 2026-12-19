import { useQuery } from "@tanstack/react-query";
import { listAreas, listSports } from "../api/reference";

/** その他: the host names the sport on the game; not a profile sport. */
export const OTHER_SPORT = "other";

// Reference lists change only with a deploy, so they are cached for the session.
export function useReferenceData() {
  const sports = useQuery({ queryKey: ["sports"], queryFn: listSports, staleTime: Infinity });
  const areas = useQuery({ queryKey: ["areas"], queryFn: listAreas, staleTime: Infinity });
  return { sports: sports.data ?? [], areas: areas.data ?? [] };
}
