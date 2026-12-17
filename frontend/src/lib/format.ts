import type { Level } from "./types";

export const usd = (n: number | null | undefined, d = 2): string =>
  n == null ? "n/a" : n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: d, maximumFractionDigits: d });
export const usdCompact = (n: number): string =>
  n >= 1e6 ? `$${(n / 1e6).toFixed(2)}M` : n >= 1e4 ? `$${(n / 1e3).toFixed(1)}K` : usd(n, 0);
export const num = (n: number): string => n.toLocaleString("en-US");
export const pct = (n: number, d = 1): string => `${n.toFixed(d)}%`;
export const dt = (s: string | null | undefined): string => {
  if (!s) return "n/a";
  const d = new Date(s.endsWith("Z") ? s : s + "Z");
  return d.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
};
export const dateOnly = (s: string): string => new Date(s + "T00:00:00Z").toLocaleDateString("en-GB", { day: "2-digit", month: "short", timeZone: "UTC" });
export const relTime = (s: string): string => {
  const d = new Date(s.endsWith("Z") ? s : s + "Z").getTime();
  const sec = Math.round((Date.now() - d) / 1000);
  if (sec < 5) return "just now";
  if (sec < 60) return `${sec}s ago`;
  if (sec < 3600) return `${Math.round(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.round(sec / 3600)}h ago`;
  return `${Math.round(sec / 86400)}d ago`;
};
export const title = (s: string): string => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const LEVEL_HEX: Record<Level, string> = { low: "#10b981", medium: "#f59e0b", high: "#ef4444" };
export const LEVEL_LABEL: Record<Level, string> = { low: "Low risk", medium: "Medium risk", high: "High risk" };
export const levelOf = (score: number): Level => (score >= 70 ? "high" : score >= 30 ? "medium" : "low");

export const ACTION_LABEL: Record<string, string> = {
  approve: "Approve", request_verification: "Request verification", manual_review: "Manual review", temporary_hold: "Temporary hold",
};
export const ACTION_TONE: Record<string, "ok" | "warn" | "bad" | "info"> = {
  approve: "ok", request_verification: "warn", manual_review: "warn", temporary_hold: "bad",
};
