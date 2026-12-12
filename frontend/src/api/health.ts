import type { Health } from "../types/api";
import { apiGet } from "./client";

export const getHealth = () => apiGet<Health>("/health");
