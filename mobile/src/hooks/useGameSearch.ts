import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useLocalSearchParams } from "expo-router";
import { currentCoords, LocationDenied } from "../lib/location";
import { useAuth } from "./useAuth";
import { searchGames, type GameQuery } from "../api/games";
import { PERIOD_HOURS, periodRange, type Period } from "../lib/time";

export type GameSort = "soon" | "near";
export type GameFilters = {
  sport: string;
  area: string;
  period: Period;
  hasSeats: boolean;
  friends: boolean;
  sort: GameSort;
  /** Kilometres around the viewer; 0 for no limit. Only with sort "near". */
  radiusKm: number;
};

/** Where the viewer is, for 近い順. Asked for when the chip is pressed, kept for this screen only. */
export type Locating =
  | { state: "idle" | "locating" }
  | { state: "located"; lat: number; lng: number }
  | { state: "denied" | "unavailable" };

// About 100 m: enough for "2.3km", and a few steps do not refetch the list.
const round3 = (n: number) => Math.round(n * 1000) / 1000;

export function useGameSearch() {
  const { user } = useAuth();
  // `/?friends=1` opens the list on friends' games (linked from the friends screen).
  const params = useLocalSearchParams<{ friends?: string }>();
  const [filters, setFilters] = useState<GameFilters>(() => ({
    sport: "",
    area: "",
    period: "",
    hasSeats: false,
    friends: params.friends === "1",
    sort: "soon",
    radiusKm: 0,
  }));
  const [locating, setLocating] = useState<Locating>({ state: "idle" });
  const update = (changes: Partial<GameFilters>) => setFilters((f) => ({ ...f, ...changes }));

  /** Press of 近い順: ask for the position the first time, then sort by distance. */
  const sortByDistance = (on: boolean) => {
    if (!on) return update({ sort: "soon", radiusKm: 0 });
    if (locating.state === "located") return update({ sort: "near" });
    setLocating({ state: "locating" });
    // A recent reading is fine for sorting a list; no need to wait for GPS.
    currentCoords({ precise: false }).then(
      (coords) => {
        setLocating({ state: "located", lat: round3(coords.latitude), lng: round3(coords.longitude) });
        update({ sort: "near" });
      },
      (error) => setLocating({ state: error instanceof LocationDenied ? "denied" : "unavailable" }),
    );
  };

  const range = periodRange(filters.period);
  const here = locating.state === "located" ? { lat: locating.lat, lng: locating.lng } : undefined;
  const near = filters.sort === "near" && !!here;
  const query: GameQuery = {
    sport: filters.sport || undefined,
    area: filters.area || undefined,
    date_from: range.from,
    date_to: range.to,
    within_hours: PERIOD_HOURS[filters.period],
    has_seats: filters.hasSeats,
    // Only meaningful when signed in; the list also depends on the viewer's blocks.
    friends: filters.friends && !!user,
    // Once located, distances show in either order.
    ...here,
    sort: near ? "near" : undefined,
    radius_km: near && filters.radiusKm > 0 ? filters.radiusKm : undefined,
  };
  const games = useQuery({ queryKey: ["games", query, user?.id ?? null], queryFn: () => searchGames(query) });
  return { filters, update, games, locating, sortByDistance };
}
