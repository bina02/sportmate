import type { Sport } from "../types/api";
import { apiGet } from "./client";

export const listSports = () => apiGet<Sport[]>("/sports");
export const listAreas = () => apiGet<string[]>("/areas");
/** The municipality a pinned spot is in: the area a game there will have. Null out at sea. */
export const areaAt = (lat: number, lng: number) => apiGet<{ area: string | null }>("/areas/at", { lat, lng });
