export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";
export const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL?.replace(/\/$/, "") ||
  (typeof window !== "undefined" ? `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}` : "");

export function getMediaUrl(path: string): string {
  if (!path) return "";
  return `${API_BASE_URL}/api/generate/media?path=${encodeURIComponent(path)}`;
}

export async function apiFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const response = await fetch(input, { ...init, credentials: "include" });
  if (response.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event("studio:unauthorized"));
    throw new Error("Authentication required");
  }
  if (!response.ok) {
    const errorText = await response.text().catch(() => "");
    throw new Error(`API error ${response.status} (${response.statusText}): ${errorText}`);
  }
  return response;
}

/** The plain reason inside a failed apiFetch (the server's "detail" text), for showing to a person. */
export function errorText(e: unknown): string {
  const raw = e instanceof Error ? e.message : String(e);
  const body = raw.replace(/^API error \d+ \([^)]*\): /, "");
  try {
    const j = JSON.parse(body);
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map((d: { msg?: string }) => d.msg || "").join("; ");
  } catch { /* not JSON: show the text as it is */ }
  return body || raw;
}
