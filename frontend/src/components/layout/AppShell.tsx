import { Suspense } from "react";
import { Outlet } from "react-router";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { BottomNav } from "./BottomNav";
import { Loading } from "./Screen";

/**
 * The app frame. Keeps the live connection open on every screen while signed in.
 * Screens off the tab bar are lazy-loaded; the spinner shows while their chunk arrives.
 */
export function AppShell() {
  useLiveEvents();
  return (
    <div className="app">
      <Suspense fallback={<Loading />}>
        <Outlet />
      </Suspense>
    </div>
  );
}

/** Screens reached from the tab bar show it underneath. */
export function TabLayout() {
  return (
    <div className="screen with-nav">
      <Outlet />
      <BottomNav />
    </div>
  );
}
