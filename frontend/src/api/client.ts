import { tokenStorage } from "../auth/tokenStorage";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {
    super(`API error ${status}`);
  }

  /** FastAPI puts a message string (or a list of validation errors) in `detail`. */
  get detail(): string | undefined {
    const detail = (this.body as { detail?: unknown } | null)?.detail;
    return typeof detail === "string" ? detail : undefined;
  }
}

type Params = Record<string, string | number | undefined>;

// Called when an authenticated request comes back 401 (expired or revoked token).
let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

async function request<T>(
  method: string,
  path: string,
  options: { params?: Params; body?: unknown; form?: FormData } = {},
): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options.params ?? {})) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  const qs = query.toString();

  const headers: Record<string, string> = { Accept: "application/json" };
  // FormData sets its own multipart Content-Type with the boundary.
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const token = tokenStorage.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${BASE_URL}${path}${qs ? `?${qs}` : ""}`, {
    method,
    headers,
    body: options.form ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) onUnauthorized();
    throw new ApiError(response.status, body);
  }
  return body as T;
}

export const apiGet = <T>(path: string, params?: Params) => request<T>("GET", path, { params });
export const apiPost = <T>(path: string, body?: unknown) => request<T>("POST", path, { body });
export const apiPatch = <T>(path: string, body: unknown) => request<T>("PATCH", path, { body });
export const apiPut = <T>(path: string, body: unknown) => request<T>("PUT", path, { body });
/** POST one file as multipart/form-data, in the `file` field. */
export const apiUpload = <T>(path: string, file: Blob, filename: string, method: "POST" | "PUT" = "POST") => {
  const form = new FormData();
  form.append("file", file, filename);
  return request<T>(method, path, { form });
};
export const apiDelete = <T = void>(path: string, body?: unknown) => request<T>("DELETE", path, { body });
