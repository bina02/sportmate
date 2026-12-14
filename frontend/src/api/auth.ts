import type { SignupInput, TokenResponse } from "../types/api";
import { apiPost } from "./client";

export const signup = (input: SignupInput) => apiPost<TokenResponse>("/auth/signup", input);
export const login = (email: string, password: string) => apiPost<TokenResponse>("/auth/login", { email, password });
