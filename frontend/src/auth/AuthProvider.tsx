import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import * as authApi from "../api/auth";
import { setUnauthorizedHandler } from "../api/client";
import { getMe } from "../api/users";
import type { MyProfile, SignupInput, TokenResponse } from "../types/api";
import { forgetPushDevice, syncPushDevice } from "../pwa";
import { tokenStorage } from "./tokenStorage";

type AuthState = {
  user: MyProfile | undefined;
  /** True while a stored token is being checked against the API on startup. */
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (input: SignupInput) => Promise<void>;
  /** Sign in with a session the API already issued (LINE/Google sign-in). */
  acceptSession: (response: TokenResponse) => void;
  /** Sign out. `accountDeleted`: the account was just deleted (退会); the login page says so. */
  logout: (options?: { accountDeleted?: boolean }) => void;
  /** The last sign-out was because the account was deleted. */
  accountDeleted: boolean;
};

export const AuthContext = createContext<AuthState | null>(null);

export const ME_KEY = ["me"] as const;

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [hasToken, setHasToken] = useState(() => tokenStorage.get() !== null);
  const [accountDeleted, setAccountDeleted] = useState(false);

  const me = useQuery({ queryKey: ME_KEY, queryFn: getMe, enabled: hasToken, retry: false });

  const logout = useCallback((options?: { accountDeleted?: boolean }) => {
    // Sent with the token still set; the device stops getting this account's pushes.
    // A deleted account's devices are already gone on the server.
    if (!options?.accountDeleted) forgetPushDevice();
    setAccountDeleted(options?.accountDeleted ?? false);
    tokenStorage.clear();
    setHasToken(false);
    queryClient.removeQueries({ queryKey: ME_KEY });
  }, [queryClient]);

  const userId = me.data?.id;
  useEffect(() => {
    if (userId !== undefined) syncPushDevice().catch(() => undefined);
  }, [userId]);

  // A 401 on any request means the token expired or the account is gone.
  useEffect(() => setUnauthorizedHandler(() => logout()), [logout]);

  const accept = useCallback(
    (response: TokenResponse) => {
      tokenStorage.set(response.access_token);
      setAccountDeleted(false);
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
      acceptSession: accept,
      logout,
      accountDeleted,
    }),
    [hasToken, me.data, me.isPending, accept, logout, accountDeleted],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
