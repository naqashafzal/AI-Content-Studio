/**
 * web/src/lib/handoff.ts
 *
 * Seamless 1-click pipeline handoff between Studio workspaces
 * (Intelligence Hub -> Director -> Retention Lab -> Global Dubbing).
 */

export interface StudioHandoffPayload {
  topic?: string;
  script?: string;
  platform?: string;
  source?: string;
}

const STORAGE_KEY = "ai_studio_pipeline_handoff_v3";

export function saveStudioHandoff(payload: StudioHandoffPayload) {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota errors
  }
}

export function consumeStudioHandoff(): StudioHandoffPayload | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    window.sessionStorage.removeItem(STORAGE_KEY);
    return JSON.parse(raw) as StudioHandoffPayload;
  } catch {
    return null;
  }
}
