import type { Sport } from "../types/api";
import { apiGet } from "./client";

export const listSports = () => apiGet<Sport[]>("/sports");
export const listAreas = () => apiGet<string[]>("/areas");
