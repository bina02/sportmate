import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import * as authApi from "../api/auth";
import { setUnauthorizedHandler } from "../api/client";
import { getMe } from "../api/users";
import type { MyProfile, SignupInput, TokenResponse } from "../types/api";
import { tokenStorage } from "./tokenStorage";

type AuthState = {
  user: MyProfile | undefined;
  /** True while a stored token is being checked against the API on startup. */
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (input: SignupInput) => Promise<void>;
  logout: () => void;
};

export const AuthContext = createContext<AuthState | null>(null);

export const ME_KEY = ["me"] as const;

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [hasToken, setHasToken] = useState(() => tokenStorage.get() !== null);

  const me = useQuery({ queryKey: ME_KEY, queryFn: getMe, enabled: hasToken, retry: false });

  const logout = useCallback(() => {
    tokenStorage.clear();
    setHasToken(false);
    queryClient.removeQueries({ queryKey: ME_KEY });
  }, [queryClient]);

  // A 401 on any request means the token expired or the account is gone.
  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const accept = useCallback(
    (response: TokenResponse) => {
      tokenStorage.set(response.access_token);
      queryClient.setQueryData(ME_KEY, response.user);
      setHasToken(true);
    },
    [queryClient],
  );

  const value = useMemo<AuthState>(
    () => ({
      user: hasToken ? me.data : undefined,
      isLoading: hasToken && me.isPending,
      login: async (email, password) => accept(await authApi.login(email, password)),
      signup: async (input) => accept(await authApi.signup(input)),
      logout,
    }),
    [hasToken, me.data, me.isPending, accept, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
