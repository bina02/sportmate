import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getHealth } from "../api/health";
import { searchVenues } from "../api/venues";

export const SPORTS = [
  { code: "", label: "すべて" },
  { code: "soccer", label: "サッカー" },
  { code: "futsal", label: "フットサル" },
  { code: "basketball", label: "バスケ" },
  { code: "volleyball", label: "バレー" },
  { code: "badminton", label: "バドミントン" },
  { code: "tennis", label: "テニス" },
] as const;

export function useVenueSearch() {
  const [sport, setSport] = useState("");
  const health = useQuery({ queryKey: ["health"], queryFn: getHealth });
  const venues = useQuery({
    queryKey: ["venues", sport],
    queryFn: () => searchVenues({ sport: sport || undefined }),
  });
  return { sport, setSport, health, venues };
}
