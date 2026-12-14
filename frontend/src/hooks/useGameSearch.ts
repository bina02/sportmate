import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useAuth } from "./useAuth";
import { searchGames, type GameQuery } from "../api/games";
import { periodRange, type Period } from "../time";

export type GameFilters = { sport: string; area: string; period: Period; hasSeats: boolean; friends: boolean };

export function useGameSearch() {
  const { user } = useAuth();
  const [filters, setFilters] = useState<GameFilters>({ sport: "", area: "", period: "", hasSeats: false, friends: false });
  const range = periodRange(filters.period);
  const query: GameQuery = {
    sport: filters.sport || undefined,
    area: filters.area || undefined,
    date_from: range.from,
    date_to: range.to,
    has_seats: filters.hasSeats,
    // Only meaningful when signed in; the list also depends on the viewer's blocks.
    friends: filters.friends && !!user,
  };
  const games = useQuery({ queryKey: ["games", query, user?.id ?? null], queryFn: () => searchGames(query) });
  const update = (changes: Partial<GameFilters>) => setFilters((f) => ({ ...f, ...changes }));
  return { filters, update, games };
}
