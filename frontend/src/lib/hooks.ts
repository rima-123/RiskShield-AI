import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useApp } from "../context/AppContext";

export interface Remote<T> { data: T | null; error: string | null; loading: boolean; reload: () => void }

/** GET a path; reloads when `path` or the global data version changes, optionally polls. */
export function useApi<T>(path: string | null, pollMs = 0): Remote<T> {
  const { dataVersion, autoRefresh } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const load = useCallback(async (silent: boolean) => {
    if (!path) return;
    const my = ++seq.current;
    if (!silent) setLoading(true);
    try {
      const d = await api.get<T>(path);
      if (my === seq.current) { setData(d); setError(null); }
    } catch (e) {
      if (my === seq.current) setError((e as Error).message);
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => { void load(false); }, [load, dataVersion]);
  useEffect(() => {
    if (!pollMs || !autoRefresh) return;
    const id = setInterval(() => { if (!document.hidden) void load(true); }, pollMs);
    return () => clearInterval(id);
  }, [pollMs, autoRefresh, load]);
  return { data, error, loading, reload: () => void load(false) };
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => { const id = setTimeout(() => setV(value), ms); return () => clearTimeout(id); }, [value, ms]);
  return v;
}
