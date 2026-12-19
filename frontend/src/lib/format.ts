export const fmtDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
export const fmtDateTime = (iso: string) => new Date(iso).toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
export function pct(p: number): string {
  const v = p * 100;
  if (v < 0.05) return "<0.1%";
  if (v >= 99.95) return ">99.9%";
  return `${v.toFixed(1)}%`;
}
export const fmtNum = (n: number | null | undefined, d = 3) => (n == null ? "-" : n.toFixed(d));
export function formatFeatureValue(meta: { type: string; unit?: string; values?: Record<string, string> }, v: number): string {
  if (meta.type === "numeric") return !meta.unit ? `${v}` : meta.unit.includes("–") ? `${v} (scale ${meta.unit})` : `${v} ${meta.unit}`;
  return meta.values?.[String(v)] ?? String(v);
}
