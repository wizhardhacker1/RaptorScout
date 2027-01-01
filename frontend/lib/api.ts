export type User = {
  id: string;
  email: string;
  full_name: string;
  mfa_enabled: boolean;
  onboarding_complete: boolean;
  auto_apply_enabled: boolean;
  review_queue_enabled: boolean;
  role: string;
  must_change_password?: boolean;
  disabled?: boolean;
  has_avatar?: boolean;
  trial?: {
    active: boolean;
    expired: boolean;
    ends_at: string | null;
    application_limit: number | null;
    applications_used: number;
  };
  proxy_inbox: string;
};

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie.split("; ").find((row) => row.startsWith("rs_csrf="));
  return match ? decodeURIComponent(match.split("=")[1]) : "";
}

export async function ensureCsrf(): Promise<string> {
  const existing = csrfToken();
  if (existing) return existing;
  const res = await fetch("/api/auth/csrf", { credentials: "include" });
  const data = await res.json();
  return data.csrf_token as string;
}

function readableError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String((item as { msg: string }).msg) : ""))
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  return "The request failed.";
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes(method)) {
    headers.set("X-CSRF-Token", await ensureCsrf());
  }
  let res = await fetch(path, { ...init, headers, credentials: "include" });
  if (res.status === 401 && path !== "/api/auth/refresh" && path !== "/api/auth/login") {
    const refreshed = await fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": await ensureCsrf() },
    });
    if (refreshed.ok) res = await fetch(path, { ...init, headers, credentials: "include" });
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new Error(readableError(detail));
  }
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return (await res.json()) as T;
  return undefined as T;
}

export async function currentUser(): Promise<User | null> {
  try {
    const data = await api<{ user: User }>("/api/auth/me");
    return data.user;
  } catch {
    return null;
  }
}
