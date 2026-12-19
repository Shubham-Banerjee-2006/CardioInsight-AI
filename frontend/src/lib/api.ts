import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import type { ApiErrorBody } from "./types";

export const api = axios.create({ baseURL: "/api", withCredentials: true, timeout: 30000 });

function csrfCookie(): string {
  const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

api.interceptors.request.use((cfg: InternalAxiosRequestConfig) => {
  const method = (cfg.method ?? "get").toLowerCase();
  if (!["get", "head", "options"].includes(method)) cfg.headers.set("X-CSRF-Token", csrfCookie());
  return cfg;
});

let refreshing: Promise<void> | null = null;
let onSessionExpired: () => void = () => {};
export const setSessionExpiredHandler = (fn: () => void) => { onSessionExpired = fn; };

const NO_REFRESH = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout", "/auth/forgot-password", "/auth/reset-password", "/auth/verify-email", "/auth/resend-verification/public"];

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const cfg = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    if (error.response?.status === 401 && cfg && !cfg._retried && !NO_REFRESH.some((p) => cfg.url?.startsWith(p))) {
      cfg._retried = true;
      try {
        refreshing = refreshing ?? api.post("/auth/refresh").then(() => undefined).finally(() => { refreshing = null; });
        await refreshing;
        return api(cfg);
      } catch {
        onSessionExpired();
      }
    }
    return Promise.reject(error);
  },
);

export interface FriendlyError { message: string; fields?: Record<string, string>; status?: number; code?: string }

export function toFriendlyError(err: unknown): FriendlyError {
  if (axios.isAxiosError(err)) {
    if (!err.response) return { message: err.code === "ECONNABORTED" ? "The request timed out. Please try again." : "Cannot reach the server. Check your connection and try again." };
    const body = err.response.data as Partial<ApiErrorBody> | undefined;
    const retry = err.response.headers?.["retry-after"];
    const st = err.response.status;
    let message = typeof body?.detail === "string" ? body.detail
      : st >= 500 ? "The server could not complete the request. Make sure the backend is running, then try again."
      : st === 404 ? "The requested service was not found. Check that the frontend is pointed at the right API."
      : "The request was rejected. Please check what you entered and try again.";
    if (err.response.status === 429 && retry) message += ` (try again in ${retry}s)`;
    const code = err.response.headers?.["x-error-code"] as string | undefined;
    return { message, fields: body?.fields, status: err.response.status, code };
  }
  return { message: "Something went wrong. Please try again." };
}

export async function downloadFile(url: string, fallbackName: string) {
  const res = await api.get(url, { responseType: "blob" });
  const cd = res.headers["content-disposition"] as string | undefined;
  const name = cd?.match(/filename="?([^"]+)"?/)?.[1] ?? fallbackName;
  const href = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = href; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
