import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, Plus, Search, Upload } from "lucide-react";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { api, qs } from "../lib/api";
import { useApi, useDebounced } from "../lib/hooks";
import { ACTION_LABEL, ACTION_TONE, dt, title, usd } from "../lib/format";
import type { Paged, Txn } from "../lib/types";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, RiskBadge, Skeleton, inputCls } from "../components/ui";
import { NewTransactionModal } from "../components/NewTransactionModal";
import { UploadModal } from "../components/UploadModal";

type Sort = "timestamp" | "amount" | "risk_score";

export default function Transactions() {
  const [sp] = useSearchParams();
  const { openTxn } = useApp();
  const { toast } = useToast();
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [source, setSource] = useState("");
  const [minAmt, setMinAmt] = useState("");
  const [flagged, setFlagged] = useState(sp.get("flagged_only") === "1");
  const [sort, setSort] = useState<Sort>("timestamp");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [showNew, setShowNew] = useState(false);
  const [showUp, setShowUp] = useState(false);
  const dSearch = useDebounced(search);
  const dMin = useDebounced(minAmt);
  const filters = useMemo(() => ({ search: dSearch, risk_level: level, transaction_type: type, status, source, min_amount: dMin, flagged_only: flagged }), [dSearch, level, type, status, source, dMin, flagged]);
  const path = `/api/transactions${qs({ ...filters, page, page_size: 20, sort, order })}`;
  const { data, error, loading, reload } = useApi<Paged<Txn>>(path, 10000);
  const reset = <T,>(fn: (v: T) => void) => (v: T) => { fn(v); setPage(1); };
  const toggleSort = (s: Sort) => { if (sort === s) setOrder(order === "desc" ? "asc" : "desc"); else { setSort(s); setOrder("desc"); } setPage(1); };
  const Th = ({ s, children, right }: { s?: Sort; children: React.ReactNode; right?: boolean }) => (
    <th className={`px-3 py-2.5 text-xs font-medium text-muted ${right ? "text-right" : "text-left"}`} aria-sort={s && sort === s ? (order === "desc" ? "descending" : "ascending") : undefined}>
      {s ? <button className="inline-flex items-center gap-1 hover:text-fg" onClick={() => toggleSort(s)}>{children}{sort === s && (order === "desc" ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}</button> : children}
    </th>
  );
  const exportCsv = () => api.download(`/api/reports/transactions.csv${qs({ ...filters, limit: 20000 })}`, "riskshield_transactions.csv").then(() => toast("success", "CSV exported with current filters")).catch((e) => toast("error", e.message));
  return (
    <>
      <PageHeader title="Transactions" subtitle="Every transaction is scored by the four-agent pipeline. Click a row for the full explanation, evidence and counterfactuals."
        actions={<><Button variant="outline" icon={<Upload className="h-4 w-4" />} onClick={() => setShowUp(true)}>Upload CSV</Button><Button variant="outline" icon={<Download className="h-4 w-4" />} onClick={exportCsv}>Export CSV</Button><Button icon={<Plus className="h-4 w-4" />} onClick={() => setShowNew(true)}>New transaction</Button></>} />
      <Card pad={false}>
        <div className="flex flex-wrap items-end gap-3 border-b border-line p-4">
          <div className="relative min-w-[200px] flex-1"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input aria-label="Search transactions" className={`${inputCls} pl-9`} placeholder="Search ID, customer, merchant, city, beneficiary..." value={search} onChange={(e) => reset(setSearch)(e.target.value)} /></div>
          <select aria-label="Risk level" className={`${inputCls} !w-auto`} value={level} onChange={(e) => reset(setLevel)(e.target.value)}><option value="">All risk levels</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select>
          <select aria-label="Transaction type" className={`${inputCls} !w-auto`} value={type} onChange={(e) => reset(setType)(e.target.value)}><option value="">All types</option>{["purchase", "transfer", "bill_payment", "withdrawal", "salary"].map((t) => <option key={t} value={t}>{title(t)}</option>)}</select>
          <select aria-label="Status" className={`${inputCls} !w-auto`} value={status} onChange={(e) => reset(setStatus)(e.target.value)}><option value="">Any status</option><option value="success">Success</option><option value="failed">Failed</option></select>
          <select aria-label="Source" className={`${inputCls} !w-auto`} value={source} onChange={(e) => reset(setSource)(e.target.value)}><option value="">All sources</option><option value="seed">Seed data</option><option value="simulator">Simulator</option><option value="upload">Upload</option><option value="api">API</option></select>
          <input aria-label="Minimum amount" type="number" min="0" className={`${inputCls} !w-32`} placeholder="Min $" value={minAmt} onChange={(e) => reset(setMinAmt)(e.target.value)} />
          <label className="flex cursor-pointer items-center gap-2 pb-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-brand" checked={flagged} onChange={(e) => reset(setFlagged)(e.target.checked)} />Flagged only</label>
        </div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-sm">
            <thead className="border-b border-line bg-bg/40"><tr><Th s="timestamp">Time</Th><Th>ID</Th><Th>Customer</Th><Th>Merchant</Th><Th>Type</Th><Th s="amount" right>Amount</Th><Th s="risk_score">Risk</Th><Th>Recommended</Th><Th>Source</Th></tr></thead>
            <tbody>
              {loading && !data ? Array.from({ length: 8 }).map((_, i) => <tr key={i}><td colSpan={9} className="px-3 py-2"><Skeleton className="h-6" /></td></tr>) :
                data?.items.map((t) => (
                  <tr key={t.id} tabIndex={0} onClick={() => openTxn(t.id)} onKeyDown={(e) => e.key === "Enter" && openTxn(t.id)} className="cursor-pointer border-b border-line/50 transition hover:bg-brand/5 focus-visible:bg-brand/10">
                    <td className="whitespace-nowrap px-3 py-2.5 text-xs text-muted">{dt(t.timestamp)}</td>
                    <td className="px-3 font-mono text-xs">{t.id}</td>
                    <td className="px-3"><div className="text-xs font-medium">{t.customer_name}</div><div className="text-[11px] text-muted">{t.customer_id}</div></td>
                    <td className="max-w-[200px] truncate px-3 text-xs">{t.merchant}<div className="text-[11px] text-muted">{t.location}, {t.country}</div></td>
                    <td className="px-3 text-xs">{title(t.transaction_type)}{t.status === "failed" && <Badge tone="bad" className="ml-1">failed</Badge>}</td>
                    <td className="tabular px-3 text-right font-medium">{usd(t.amount)}</td>
                    <td className="px-3"><RiskBadge level={t.risk_level} score={t.risk_score} /></td>
                    <td className="px-3">{t.recommended_action && <Badge tone={ACTION_TONE[t.recommended_action]}>{ACTION_LABEL[t.recommended_action]}</Badge>}</td>
                    <td className="px-3 text-[11px] text-muted">{t.source}</td>
                  </tr>
                ))}
            </tbody>
          </table>
          {data && data.items.length === 0 && <Empty icon={<Search className="h-5 w-5" />} title="No transactions match these filters" hint="Try clearing a filter or searching for a different term." />}
        </div>
        <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted">
          <span>{data ? `${data.total.toLocaleString()} transactions` : ""}</span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} icon={<ChevronLeft className="h-3.5 w-3.5" />} />
            <span className="tabular">Page {page} of {data?.pages ?? 1}</span>
            <Button size="sm" variant="outline" aria-label="Next page" disabled={!data || page >= data.pages} onClick={() => setPage(page + 1)} icon={<ChevronRight className="h-3.5 w-3.5" />} />
          </div>
        </div>
      </Card>
      <NewTransactionModal open={showNew} onClose={() => setShowNew(false)} />
      <UploadModal open={showUp} onClose={() => setShowUp(false)} />
    </>
  );
}
