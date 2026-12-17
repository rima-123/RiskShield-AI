import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

interface AppState {
  theme: "dark" | "light"; toggleTheme: () => void;
  analyst: string; setAnalyst: (s: string) => void;
  autoRefresh: boolean; setAutoRefresh: (b: boolean) => void;
  dataVersion: number; bump: () => void;
  openTxn: (id: string) => void; txnId: string | null; closeTxn: () => void;
}
const Ctx = createContext<AppState | null>(null);
export const useApp = (): AppState => {
  const c = useContext(Ctx);
  if (!c) throw new Error("useApp must be used inside <AppProvider>");
  return c;
};
const read = (k: string, d: string): string => { try { return localStorage.getItem(k) ?? d; } catch { return d; } };
const write = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } };

export function AppProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<"dark" | "light">(read("rs-theme", "dark") === "light" ? "light" : "dark");
  const [analyst, setAnalystState] = useState(read("rs-analyst", "analyst"));
  const [autoRefresh, setAuto] = useState(read("rs-auto", "1") === "1");
  const [dataVersion, setVersion] = useState(0);
  const [txnId, setTxnId] = useState<string | null>(null);
  useEffect(() => { document.documentElement.classList.toggle("dark", theme === "dark"); write("rs-theme", theme); }, [theme]);
  const value = useMemo<AppState>(() => ({
    theme, toggleTheme: () => setTheme((t) => (t === "dark" ? "light" : "dark")),
    analyst, setAnalyst: (s) => { setAnalystState(s); write("rs-analyst", s); },
    autoRefresh, setAutoRefresh: (b) => { setAuto(b); write("rs-auto", b ? "1" : "0"); },
    dataVersion, bump: () => setVersion((v) => v + 1),
    openTxn: (id) => setTxnId(id), txnId, closeTxn: () => setTxnId(null),
  }), [theme, analyst, autoRefresh, dataVersion, txnId]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
