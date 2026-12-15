import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { isStandalone } from "../pwa";
import { Loading } from "./layout/Screen";

/** Sends signed-out visitors to the login page, then back here after they sign in. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

/**
 * The website lets visitors browse games without an account. The app installed on the
 * home screen opens on the login screen instead, like a native app.
 */
export function AppStartGate({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  if (!isStandalone()) return children;
  if (isLoading) return <Loading />;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}
