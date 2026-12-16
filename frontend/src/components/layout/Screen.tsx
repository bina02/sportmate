import { useEffect, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { Icon } from "../ui/Icon";

type Props = {
  title: ReactNode;
  /** Shows a back button. A path goes there; `true` goes back in history. */
  back?: string | true;
  /** Buttons at the right end of the top bar. */
  actions?: ReactNode;
  /** The screen's main action, kept visible at the bottom. */
  footer?: ReactNode;
  /** Something between the top bar and the body, such as tabs. */
  below?: ReactNode;
  bodyClassName?: string;
  children: ReactNode;
};

// The path shown at each place in this tab's history, by React Router's index.
const pathAt = new Map<number, string>();
const historyIndex = (): number | undefined => window.history.state?.idx;

/**
 * Leave this screen. `true` goes back in history. A path is the screen's parent: when
 * the previous entry is that parent this steps back to it, so the browser's own back
 * button then leaves the parent instead of returning here; otherwise this screen gives
 * its place in history to the parent. `fallback` is where `true` goes when there is no
 * earlier entry in this tab.
 */
export function useLeave(back: string | true | undefined, fallback = "/") {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => {
    const idx = historyIndex();
    if (idx !== undefined) pathAt.set(idx, pathname);
  }, [pathname]);

  return () => {
    const idx = historyIndex() ?? 0;
    if (back === true) {
      // Opened directly (a shared link or a notification): there is nothing to go back to.
      if (idx > 0) navigate(-1);
      else navigate(fallback, { replace: true });
    } else if (back) {
      if (idx > 0 && pathAt.get(idx - 1) === back) navigate(-1);
      else navigate(back, { replace: true });
    }
  };
}

/** One screen: a top bar, the scrolling body and an optional fixed action. */
export function Screen({ title, back, actions, footer, below, bodyClassName, children }: Props) {
  const goBack = useLeave(back);
  return (
    <div className="screen">
      <header className={back ? "topbar has-back" : "topbar"}>
        {back && (
          <button className="icon-btn" onClick={goBack} aria-label="戻る">
            <Icon name="back" />
          </button>
        )}
        <h1>{title}</h1>
        {actions && <div className="actions">{actions}</div>}
      </header>
      {below}
      <div className={bodyClassName ? `body ${bodyClassName}` : "body"}>{children}</div>
      {footer && <div className="footer">{footer}</div>}
    </div>
  );
}

export function Loading() {
  return <p className="spinner">読み込み中…</p>;
}
