/** Assessment progress is saved only on this device, only when the user explicitly opts in. */
const key = (uid: string) => `ci_draft_v1_${uid}`;
export interface Draft { values: Record<string, number | undefined>; step: number }
export function loadDraft(uid: string): Draft | null {
  try { const r = localStorage.getItem(key(uid)); return r ? (JSON.parse(r) as Draft) : null; } catch { return null; }
}
export function saveDraft(uid: string, d: Draft) { try { localStorage.setItem(key(uid), JSON.stringify(d)); } catch { /* storage unavailable */ } }
export function clearDraft(uid: string) { try { localStorage.removeItem(key(uid)); } catch { /* ignore */ } }
