import type { TokenResponse } from "../types/api";
import { apiPost } from "./client";

/** Email + password, only for accounts made before sign-up became LINE/Google only. */
export const login = (email: string, password: string) => apiPost<TokenResponse>("/auth/login", { email, password });
