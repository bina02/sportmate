import { useEffect, useState } from "react";

/** The clock, ticking every `every` ms, so time-based things (check-in) show up on time. */
export function useNow(every = 30_000): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(timer);
  }, [every]);
  return now;
}
