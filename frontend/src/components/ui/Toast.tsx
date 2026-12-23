import { useCallback, useEffect, useState } from "react";
import { Icon } from "./Icon";

/** A short message at the bottom of the screen that goes away by itself. */
export function useToast(duration = 2500) {
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    if (text === null) return;
    const timer = setTimeout(() => setText(null), duration);
    return () => clearTimeout(timer);
  }, [text, duration]);
  const show = useCallback((message: string) => setText(message), []);
  const toast =
    text === null ? null : (
      <div className="toast" role="status">
        <Icon name="check" size={20} />
        {text}
      </div>
    );
  return { toast, show };
}
