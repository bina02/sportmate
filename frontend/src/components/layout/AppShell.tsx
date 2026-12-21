import { Suspense, useLayoutEffect } from "react";
import { Outlet, useLocation, useNavigationType } from "react-router";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { confirmationTitle, hideConfirmBanner, showConfirmBanner, useConfirmBanner } from "../../confirmBanner";
import { ConfirmBanner } from "../ConfirmBanner";
import { BottomNav } from "./BottomNav";
import { Loading } from "./Screen";

/**
 * The app frame. Keeps the live connection open on every screen while signed in, and
 * shows a banner at the top when one of the user's games is confirmed.
 * Screens off the tab bar are lazy-loaded; the spinner shows while their chunk arrives.
 */
export function AppShell() {
  const confirmation = useConfirmBanner();
  useLiveEvents((n) => {
    const title = confirmationTitle(n.kind);
    if (n.game_id && title) showConfirmBanner({ gameId: n.game_id, title, notificationId: n.id });
  });
  useScrollToTopOnNewScreen();
  return (
    <div className="app">
      {confirmation && <ConfirmBanner confirmation={confirmation} onClose={hideConfirmBanner} />}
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

/**
 * A screen opened by a link or a button starts at its top; without this the page keeps
 * the scroll position of the screen before it. Going back (POP) is left to the browser,
 * which returns to where the earlier screen was scrolled.
 */
function useScrollToTopOnNewScreen() {
  const { pathname } = useLocation();
  const type = useNavigationType();
  useLayoutEffect(() => {
    if (type !== "POP") window.scrollTo(0, 0);
  }, [pathname, type]);
}
