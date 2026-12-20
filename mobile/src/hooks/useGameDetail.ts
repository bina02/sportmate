import { useQuery } from "@tanstack/react-query";
import { getGame } from "../api/games";

export const gameKey = (id: number) => ["game", id] as const;

export function useGameDetail(id: number) {
  return useQuery({ queryKey: gameKey(id), queryFn: () => getGame(id), enabled: Number.isInteger(id) });
}
