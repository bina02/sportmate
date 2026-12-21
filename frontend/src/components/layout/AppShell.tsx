import { Suspense, useCallback, useLayoutEffect, useState } from "react";
import { Outlet, useLocation, useNavigationType } from "react-router";
import { useLiveEvents } from "../../hooks/useLiveEvents";
import { ConfirmBanner, confirmationTitle, type Confirmation } from "../ConfirmBanner";
import { BottomNav } from "./BottomNav";
import { Loading } from "./Screen";

/**
 * The app frame. Keeps the live connection open on every screen while signed in, and
 * shows a banner at the top when one of the user's games is confirmed.
 * Screens off the tab bar are lazy-loaded; the spinner shows while their chunk arrives.
 */
export function AppShell() {
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  useLiveEvents((n) => {
    if (n.game_id && confirmationTitle(n.kind)) {
      setConfirmation({ notificationId: n.id, kind: n.kind, gameId: n.game_id });
    }
  });
  const closeBanner = useCallback(() => setConfirmation(null), []);
  useScrollToTopOnNewScreen();
  return (
    <div className="app">
      {confirmation && <ConfirmBanner confirmation={confirmation} onClose={closeBanner} />}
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
