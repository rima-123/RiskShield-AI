import type { CSSProperties } from "react";

export const tooltipStyle: CSSProperties = {
  background: "rgb(var(--panel))", border: "1px solid rgb(var(--line))", borderRadius: 10, fontSize: 12, color: "rgb(var(--fg))", boxShadow: "0 8px 30px rgba(0,0,0,.3)",
};
export const tooltipLabel: CSSProperties = { color: "rgb(var(--muted))", marginBottom: 4 };
export const COLORS = { brand: "#3b82f6", cyan: "#22d3ee", low: "#10b981", medium: "#f59e0b", high: "#ef4444", violet: "#8b5cf6" };
