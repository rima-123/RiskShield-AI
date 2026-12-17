import { useRef, useState } from "react";
import { FileUp, UploadCloud } from "lucide-react";
import { api } from "../lib/api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { Button, Modal, cx } from "./ui";

interface UploadResult { filename: string; total_rows: number; valid_rows: number; invalid_rows: number; errors: { row: number; errors: string[] }[]; transactions: number; alerts: number; risk_levels: Record<string, number> }

export function UploadModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<UploadResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const { bump } = useApp();
  const { toast } = useToast();
  const go = async () => {
    if (!file) return;
    setBusy(true); setErr(null); setRes(null);
    try { const r = await api.upload<UploadResult>("/api/transactions/upload", file); setRes(r); bump(); toast("success", `Scored ${r.valid_rows} rows from ${r.filename}`); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const close = () => { setFile(null); setRes(null); setErr(null); onClose(); };
  return (
    <Modal open={open} onClose={close} wide title="Upload transactions (CSV)" footer={<><Button variant="ghost" onClick={close}>Close</Button><Button icon={<UploadCloud className="h-4 w-4" />} loading={busy} disabled={!file} onClick={go}>Validate and score</Button></>}>
      <p className="mb-3 text-xs text-muted">Required columns: <code className="text-fg">customer_id, amount, timestamp, merchant, location, transaction_type</code>. Optional: country, merchant_category, beneficiary, payment_method, status, currency. Max 5 MB / 20,000 rows. Use synthetic or anonymised data only.</p>
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] ?? null); }}
        onClick={() => input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        className={cx("flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition", drag ? "border-brand bg-brand/10" : "border-line hover:border-brand/60")}>
        <FileUp className="h-7 w-7 text-brand" /><div className="text-sm font-medium">{file ? file.name : "Drop a CSV here or click to browse"}</div>{file && <div className="text-xs text-muted">{(file.size / 1024).toFixed(1)} KB</div>}
        <input ref={input} type="file" accept=".csv,text/csv" className="hidden" aria-label="CSV file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </div>
      {err && <div role="alert" className="mt-3 rounded-lg border border-bad/40 bg-bad/10 p-3 text-sm text-red-400">{err}</div>}
      {res && (
        <div className="mt-4 space-y-3 text-sm">
          <div className="grid grid-cols-4 gap-2 text-center">
            {[["Rows", res.total_rows], ["Valid", res.valid_rows], ["Rejected", res.invalid_rows], ["Alerts", res.alerts]].map(([l, v]) => <div key={l as string} className="rounded-lg bg-line/40 p-2"><div className="tabular text-lg font-semibold">{v}</div><div className="text-[10px] uppercase text-muted">{l}</div></div>)}
          </div>
          <p className="text-xs text-muted">Risk levels of accepted rows: {res.risk_levels.high} high, {res.risk_levels.medium} medium, {res.risk_levels.low} low.</p>
          {res.errors.length > 0 && <ul className="max-h-32 space-y-1 overflow-auto rounded-lg bg-bad/10 p-2 text-xs text-red-400">{res.errors.slice(0, 10).map((e) => <li key={e.row}>Row {e.row}: {e.errors.join("; ")}</li>)}</ul>}
        </div>
      )}
    </Modal>
  );
}
