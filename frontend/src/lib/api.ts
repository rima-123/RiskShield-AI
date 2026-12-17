const BASE: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

function detailToText(d: unknown): string {
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => (e?.loc ? `${e.loc.slice(1).join(".")}: ${e.msg}` : JSON.stringify(e))).join("; ");
  if (d && typeof d === "object") return (d as any).message ?? JSON.stringify(d);
  return "Request failed";
}

async function parse(res: Response): Promise<any> {
  const text = await res.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!res.ok) throw new ApiError(detailToText(body?.detail ?? body ?? res.statusText), res.status);
  return body;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, { method, headers: body !== undefined ? { "Content-Type": "application/json" } : undefined, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError("Cannot reach the RiskShield API. Is the backend running?", 0);
  }
  return parse(res) as Promise<T>;
}

export const api = {
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  patch: <T,>(path: string, body: unknown) => request<T>("PATCH", path, body),
  async upload<T>(path: string, file: File): Promise<T> {
    const fd = new FormData();
    fd.append("file", file);
    let res: Response;
    try { res = await fetch(BASE + path, { method: "POST", body: fd }); } catch { throw new ApiError("Cannot reach the RiskShield API.", 0); }
    return parse(res) as Promise<T>;
  },
  async download(path: string, fallbackName: string): Promise<void> {
    let res: Response;
    try { res = await fetch(BASE + path); } catch { throw new ApiError("Cannot reach the RiskShield API.", 0); }
    if (!res.ok) await parse(res);
    const cd = res.headers.get("content-disposition") ?? "";
    const name = /filename="?([^";]+)"?/.exec(cd)?.[1] ?? fallbackName;
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
};

export const qs = (o: Record<string, string | number | boolean | undefined | null>): string => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};
