import type { Venue } from "../types/api";
import { apiGet } from "./client";

export type VenueQuery = { sport?: string; area?: string; q?: string };

export const searchVenues = (query: VenueQuery) => apiGet<Venue[]>("/venues", { ...query, limit: 100 });
