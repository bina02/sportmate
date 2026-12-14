import { Outlet } from "react-router";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { BottomNav } from "./BottomNav";

/** The app frame. Keeps the live connection open on every screen while signed in. */
export function AppShell() {
  useLiveEvents();
  return (
    <div className="app">
      <Outlet />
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
