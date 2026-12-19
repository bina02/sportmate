import { tokenStorage } from "../auth/tokenStorage";
import type { LiveEvent } from "../types/api";

import { API_BASE_URL } from "../lib/config";

const socketUrl = () => `${API_BASE_URL.replace(/^http/, "ws")}/ws`;

const RETRY_MS = 3_000;
const PING_MS = 25_000;

/**
 * Keeps one WebSocket to the API open and calls `onEvent` for what the server pushes.
 * Reconnects after a drop. Returns a function that closes it for good.
 */
export function connectLive(onEvent: (event: LiveEvent) => void): () => void {
  let socket: WebSocket | undefined;
  let closed = false;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let ping: ReturnType<typeof setInterval> | undefined;

  const open = () => {
    const token = tokenStorage.get();
    if (closed || !token) return;
    socket = new WebSocket(socketUrl());
    // The token goes in the first frame, not in the URL.
    socket.onopen = () => socket?.send(JSON.stringify({ type: "auth", token }));
    socket.onmessage = ({ data }) => {
      if (data === "pong") return;
      try {
        onEvent(JSON.parse(data) as LiveEvent);
      } catch {
        // Not JSON: nothing this client understands.
      }
    };
    socket.onclose = () => {
      clearInterval(ping);
      if (!closed) retry = setTimeout(open, RETRY_MS);
    };
    ping = setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send("ping"), PING_MS);
  };
  open();

  return () => {
    closed = true;
    clearTimeout(retry);
    clearInterval(ping);
    socket?.close();
  };
}
