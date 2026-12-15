import { useEffect } from "react";
import { Icon } from "../../components/ui/Icon";
import { useLeave } from "../../components/layout/Screen";

/** The two-step progress line at the top of the welcome screens, with a back button on step 2. */
export function StepsBar({ step }: { step: 1 | 2 }) {
  const goBack = useLeave("/welcome/sports");
  return (
    <div className="welcome-bar">
      {step === 2 && (
        <button className="round-btn" onClick={goBack} aria-label="戻る">
          <Icon name="back" size={18} />
        </button>
      )}
      <div className="steps-bar" aria-label={`${step} / 2`}>
        <i className="on" />
        <i className={step === 2 ? "on" : ""} />
      </div>
    </div>
  );
}

/** Each welcome step opens at its top, not where the previous one was scrolled to. */
export function useScrollTop() {
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);
}
