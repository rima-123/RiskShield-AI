import { useState } from "react";
import { FileJson, FileSpreadsheet, FileText, Search } from "lucide-react";
import { api, qs } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { Button, Card, Field, PageHeader, inputCls } from "../components/ui";

export default function Reports() {
  const { toast } = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [f, setF] = useState({ risk_level: "", flagged_only: false, transaction_type: "" });
  const [tid, setTid] = useState("");
  const get = async (key: string, path: string, name: string) => {
    setBusy(key);
    try { await api.download(path, name); toast("success", `${name} downloaded`); } catch (e) { toast("error", (e as Error).message); } finally { setBusy(null); }
  };
  const tidOk = /^[A-Za-z0-9_-]{3,32}$/.test(tid.trim());
  return (
    <>
      <PageHeader title="Reports & Exports" subtitle="Every report is generated on demand from the live database. All data is synthetic and every report carries the prototype disclaimer." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Executive risk report (PDF)" icon={<FileText className="h-4 w-4" />} subtitle="KPIs, risk distribution, top factors, open exposure and a plain-English summary.">
          <Button loading={busy === "exec"} onClick={() => get("exec", "/api/reports/executive.pdf", "riskshield_executive_report.pdf")}>Download executive report</Button>
        </Card>
        <Card title="Risk assessment report (PDF)" icon={<FileText className="h-4 w-4" />} subtitle="Highest-risk transactions with their factors, customers to watch and recommended actions.">
          <Button loading={busy === "risk"} onClick={() => get("risk", "/api/reports/risk-assessment.pdf", "riskshield_risk_assessment.pdf")}>Download risk assessment</Button>
        </Card>
        <Card title="Transactions export (CSV)" icon={<FileSpreadsheet className="h-4 w-4" />} subtitle="Scored transactions with risk score, level, action and top factors. Spreadsheet formula characters are neutralised.">
          <div className="mb-4 grid grid-cols-2 gap-3">
            <Field label="Risk level"><select className={inputCls} value={f.risk_level} onChange={(e) => setF({ ...f, risk_level: e.target.value })}><option value="">All</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></Field>
            <Field label="Type"><select className={inputCls} value={f.transaction_type} onChange={(e) => setF({ ...f, transaction_type: e.target.value })}><option value="">All</option>{["purchase", "transfer", "bill_payment", "withdrawal", "salary"].map((t) => <option key={t}>{t}</option>)}</select></Field>
            <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand" checked={f.flagged_only} onChange={(e) => setF({ ...f, flagged_only: e.target.checked })} />Flagged only (score 30 or more)</label>
          </div>
          <Button loading={busy === "csv"} onClick={() => get("csv", `/api/reports/transactions.csv${qs(f)}`, "riskshield_transactions.csv")}>Download CSV</Button>
        </Card>
        <Card title="Single transaction report" icon={<Search className="h-4 w-4" />} subtitle="Full explanation, factors, counterfactuals and agent trace for one transaction.">
          <Field label="Transaction ID"><input className={inputCls} placeholder="e.g. TXN-000123" value={tid} onChange={(e) => setTid(e.target.value)} aria-label="Transaction ID" /></Field>
          <div className="mt-4 flex flex-wrap gap-2">
            {(["pdf", "md", "json"] as const).map((fmt) => (
              <Button key={fmt} variant="outline" disabled={!tidOk} loading={busy === fmt} icon={fmt === "json" ? <FileJson className="h-4 w-4" /> : <FileText className="h-4 w-4" />}
                onClick={() => get(fmt, `/api/reports/transaction/${tid.trim()}${qs({ format: fmt })}`, `${tid.trim()}.${fmt}`)}>{fmt.toUpperCase()}</Button>))}
          </div>
          <p className="mt-3 text-[11px] text-muted">Investigation PDFs for a case are available from the Alerts & Cases page.</p>
        </Card>
      </div>
    </>
  );
}
