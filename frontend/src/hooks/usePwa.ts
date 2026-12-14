import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { disablePush, enablePush, installState, onInstallChange, promptInstall, pushState, type PushState } from "../pwa";

export function useInstall() {
  const state = useSyncExternalStore(onInstallChange, installState);
  return { state, install: promptInstall };
}

export function usePushNotifications() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    pushState()
      .then(setState)
      .catch(() => setState("unavailable"));
  }, []);

  const run = useCallback(async (action: () => Promise<PushState>) => {
    setBusy(true);
    setFailed(false);
    try {
      setState(await action());
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }, []);

  return {
    state,
    busy,
    failed,
    enable: () => run(enablePush),
    disable: () => run(disablePush),
  };
}
