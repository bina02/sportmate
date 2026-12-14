import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useAuth } from "./useAuth";
import { searchGames, type GameQuery } from "../api/games";

export type GameFilters = { sport: string; area: string; date: string; hasSeats: boolean; friends: boolean };

export function useGameSearch() {
  const { user } = useAuth();
  const [filters, setFilters] = useState<GameFilters>({ sport: "", area: "", date: "", hasSeats: false, friends: false });
  const query: GameQuery = {
    sport: filters.sport || undefined,
    area: filters.area || undefined,
    // One day at a time on this screen; the API also accepts a range.
    date_from: filters.date || undefined,
    date_to: filters.date || undefined,
    has_seats: filters.hasSeats,
    // Only meaningful when signed in; the list also depends on the viewer's blocks.
    friends: filters.friends && !!user,
  };
  const games = useQuery({ queryKey: ["games", query, user?.id ?? null], queryFn: () => searchGames(query) });
  const update = (changes: Partial<GameFilters>) => setFilters((f) => ({ ...f, ...changes }));
  return { filters, update, games };
}
