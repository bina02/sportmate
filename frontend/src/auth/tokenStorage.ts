// The access token lives in localStorage so a reload keeps the user signed in.
// Trade-off: any script running on the page can read it, so XSS would leak it.
// An httpOnly refresh cookie plus an in-memory access token is the planned hardening.
const KEY = "sportmate.accessToken";

export const tokenStorage = {
  get: () => localStorage.getItem(KEY),
  set: (token: string) => localStorage.setItem(KEY, token),
  clear: () => localStorage.removeItem(KEY),
};
