import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { watchInstallPrompt } from "./pwa";
import "./styles/app.css";

watchInstallPrompt();

// Screens are split into chunks. After a deploy an open tab may ask for a chunk
// that no longer exists: reload once to pick up the new build instead of failing.
window.addEventListener("vite:preloadError", (event) => {
  const last = Number(sessionStorage.getItem("chunk-reload-at") ?? 0);
  if (Date.now() - last < 10_000) return; // just reloaded: let the error surface
  sessionStorage.setItem("chunk-reload-at", String(Date.now()));
  event.preventDefault();
  window.location.reload();
});

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1 } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
