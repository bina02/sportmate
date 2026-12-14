import type { ReactNode } from "react";
import { useNavigate } from "react-router";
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

/** One screen: a top bar, the scrolling body and an optional fixed action. */
export function Screen({ title, back, actions, footer, below, bodyClassName, children }: Props) {
  const navigate = useNavigate();
  const goBack = () => {
    // Opened directly (a shared link or a notification): there is nothing to go back to.
    if (back === true && window.history.state?.idx > 0) navigate(-1);
    else navigate(typeof back === "string" ? back : "/");
  };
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
