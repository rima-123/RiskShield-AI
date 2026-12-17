import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { BellRing, CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, Download, History, Search, Send, ShieldX, UserCheck } from "lucide-react";
import { api, qs } from "../lib/api";
import { useApi, useDebounced } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { ACTION_LABEL, ACTION_TONE, dt, relTime, title, usd } from "../lib/format";
import type { Alert, AlertCounts, AuditItem, Paged, Txn } from "../lib/types";
import { Badge, Button, Card, Empty, ErrorBox, FactorBars, Modal, PageHeader, RiskBadge, Skeleton, Spinner, cx, inputCls } from "../components/ui";

const STATUS_TONE = { pending: "warn", investigating: "info", resolved: "ok" } as const;
const TABS = [["open", "Open"], ["pending", "Pending"], ["investigating", "Investigating"], ["resolved", "Resolved"], ["", "All"]] as const;

interface Detail {
  alert: Alert; transaction: Txn; customer: { id: string; name: string; home_city: string; home_country: string } | null;
  history: { id: number; timestamp: string; actor: string; action: string; details: Record<string, unknown> | null }[]; recent_activity: Txn[];
}

function CasePanel({ id, onChanged }: { id: number; onChanged: () => void }) {
  const { data, error, loading, reload } = useApi<Detail>(`/api/alerts/${id}`);
  const { analyst, bump, openTxn } = useApp();
  const { toast } = useToast();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [decide, setDecide] = useState<null | "approve" | "reject">(null);
  const [dnote, setDnote] = useState("");
  const done = () => { bump(); onChanged(); reload(); };
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try { await fn(); toast("success", ok); done(); } catch (e) { toast("error", (e as Error).message); } finally { setBusy(false); }
  };
  if (loading && !data) return <Spinner />;
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!data) return null;
  const { alert: a, transaction: t } = data;
  const resolved = a.status === "resolved";
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2"><h2 className="text-base font-semibold">Case #{a.id}</h2><RiskBadge level={t.risk_level} score={t.risk_score} /><Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge>
              {a.resolution && <Badge tone={a.resolution === "approved" ? "ok" : "bad"}>{a.resolution}</Badge>}</div>
            <p className="mt-1 text-xs text-muted">Opened {dt(a.created_at)}{a.resolved_by && <> · resolved by <b className="text-fg">{a.resolved_by}</b> {dt(a.resolved_at)}</>}</p>
          </div>
          <Button size="sm" variant="outline" icon={<Download className="h-3.5 w-3.5" />} onClick={() => api.download(`/api/reports/investigation/${a.id}.pdf`, `alert_${a.id}.pdf`).catch((e) => toast("error", e.message))}>Investigation PDF</Button>
        </div>
        <button onClick={() => openTxn(t.id)} className="mt-4 flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-bg/50 p-3 text-left transition hover:border-brand/60">
          <div className="min-w-0"><div className="text-sm font-medium">{usd(t.amount)} · {title(t.transaction_type)} · {t.merchant}</div>
            <div className="text-xs text-muted">{data.customer?.name} ({t.customer_id}) · {t.location}, {t.country} · {dt(t.timestamp)}{t.beneficiary && <> · to <span className="font-mono">{t.beneficiary}</span></>}</div></div>
          <span className="shrink-0 text-xs text-brand">Full analysis →</span>
        </button>
        <p className="mt-3 text-sm leading-relaxed">{t.explanation}</p>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs"><span className="text-muted">Agent recommendation:</span><Badge tone={ACTION_TONE[a.recommended_action]}>{ACTION_LABEL[a.recommended_action]}</Badge></div>
      </Card>

      <Card title="Decision" subtitle="Only a human decision can resolve a case. This prototype records the decision but does not move or block real money.">
        {resolved ? (
          <div className="flex flex-wrap items-center gap-3 text-sm"><CheckCircle2 className="h-5 w-5 text-ok" />Resolved: <b>{a.resolution}</b>
            <Button size="sm" variant="outline" loading={busy} onClick={() => act(() => api.patch(`/api/alerts/${a.id}/status`, { status: "investigating", analyst }), "Case reopened")}>Reopen</Button></div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {a.status === "pending" && <Button variant="outline" loading={busy} icon={<ClipboardList className="h-4 w-4" />} onClick={() => act(() => api.patch(`/api/alerts/${a.id}/status`, { status: "investigating", analyst }), "Investigation started")}>Start investigation</Button>}
            <Button variant="success" icon={<UserCheck className="h-4 w-4" />} onClick={() => setDecide("approve")}>Approve (release)</Button>
            <Button variant="danger" icon={<ShieldX className="h-4 w-4" />} onClick={() => setDecide("reject")}>Reject (block)</Button>
          </div>
        )}
      </Card>

      <Card title="Why it was flagged"><FactorBars factors={t.factors ?? []} /></Card>

      <Card title="Investigation notes" icon={<ClipboardList className="h-4 w-4" />}>
        {a.notes && a.notes.length > 0 ? (
          <ul className="mb-4 space-y-2.5">{a.notes.map((n) => <li key={n.id} className="rounded-lg bg-line/40 p-2.5 text-sm"><div className="mb-0.5 flex justify-between text-[11px] text-muted"><b className="text-fg">{n.author}</b><span>{dt(n.created_at)}</span></div>{n.note}</li>)}</ul>
        ) : <p className="mb-3 text-xs text-muted">No notes yet.</p>}
        <div className="flex gap-2">
          <textarea aria-label="Investigation note" rows={2} maxLength={2000} className={`${inputCls} resize-none`} placeholder="Add an investigation note..." value={note} onChange={(e) => setNote(e.target.value)} />
          <Button icon={<Send className="h-4 w-4" />} disabled={!note.trim()} loading={busy} onClick={() => act(async () => { await api.post(`/api/alerts/${a.id}/notes`, { note: note.trim(), analyst }); setNote(""); }, "Note added")}>Add</Button>
        </div>
      </Card>

      <Card title="Case history" subtitle="Every action is written to the audit log" icon={<History className="h-4 w-4" />}>
        <ol className="space-y-2.5 border-l border-line pl-4">
          {data.history.map((h) => (
            <li key={h.id} className="relative text-sm"><span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-brand" />
              <div className="flex flex-wrap items-baseline gap-x-2"><b className="font-medium">{title(h.action)}</b><span className="text-xs text-muted">by {h.actor}</span><span className="ml-auto text-[11px] text-muted">{dt(h.timestamp)}</span></div></li>
          ))}
        </ol>
      </Card>

      <Modal open={decide !== null} onClose={() => setDecide(null)} title={decide === "approve" ? "Approve transaction" : "Reject transaction"}
        footer={<><Button variant="ghost" onClick={() => setDecide(null)}>Cancel</Button>
          <Button variant={decide === "approve" ? "success" : "danger"} loading={busy} onClick={() => act(async () => { await api.post(`/api/alerts/${a.id}/decision`, { decision: decide, note: dnote.trim() || null, analyst }); setDecide(null); setDnote(""); }, decide === "approve" ? "Approved and logged" : "Rejected and logged")}>Confirm {decide}</Button></>}>
        <p className="text-sm">You are recording a <b>human decision</b> as <b>{analyst}</b> on {t.id} ({usd(t.amount)}). It will be written to the audit log. This demo does not control real accounts or payments.</p>
        <textarea aria-label="Decision note" rows={3} maxLength={2000} className={`${inputCls} mt-3`} placeholder="Reason / note (optional)" value={dnote} onChange={(e) => setDnote(e.target.value)} />
      </Modal>
    </div>
  );
}

function AuditTab() {
  const [page, setPage] = useState(1);
  const { data, error, loading } = useApi<{ items: AuditItem[]; total: number; page_size: number }>(`/api/audit?page=${page}&page_size=25`, 8000);
  if (error) return <ErrorBox message={error} />;
  return (
    <Card pad={false} title="Audit log" subtitle="Immutable trail of agent decisions and human actions">
      <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-sm"><thead className="border-b border-line bg-bg/40 text-left text-xs text-muted"><tr><th className="px-4 py-2">Time</th><th>Actor</th><th>Action</th><th>Entity</th><th>Details</th></tr></thead>
        <tbody>{loading && !data ? <tr><td colSpan={5}><Skeleton className="m-3 h-6" /></td></tr> : data?.items.map((r) => (
          <tr key={r.id} className="border-b border-line/50"><td className="whitespace-nowrap px-4 py-2 text-xs text-muted">{dt(r.timestamp)}</td><td className="text-xs">{r.actor}</td><td className="text-xs font-medium">{title(r.action)}</td>
            <td className="font-mono text-xs">{r.entity_type}:{r.entity_id}</td><td className="max-w-[320px] truncate text-[11px] text-muted" title={JSON.stringify(r.details)}>{r.details ? JSON.stringify(r.details) : ""}</td></tr>))}</tbody></table></div>
      <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted"><span>{data?.total.toLocaleString()} entries</span>
        <div className="flex items-center gap-2"><Button size="sm" variant="outline" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} icon={<ChevronLeft className="h-3.5 w-3.5" />} />
          <span>Page {page}</span><Button size="sm" variant="outline" aria-label="Next page" disabled={!data || page * data.page_size >= data.total} onClick={() => setPage(page + 1)} icon={<ChevronRight className="h-3.5 w-3.5" />} /></div></div>
    </Card>
  );
}

export default function Alerts() {
  const [sp, setSp] = useSearchParams();
  const [view, setView] = useState<"cases" | "audit">("cases");
  const [status, setStatus] = useState<string>("open");
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("created_at");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<number | null>(sp.get("alert") ? Number(sp.get("alert")) : null);
  const ds = useDebounced(search);
  const path = `/api/alerts${qs({ status, severity, search: ds, sort, order: "desc", page, page_size: 12 })}`;
  const { data, error, loading, reload } = useApi<Paged<Alert> & { counts: AlertCounts }>(path, 8000);
  const { dataVersion } = useApp();
  useEffect(() => { if (sel != null) setSp({ alert: String(sel) }, { replace: true }); }, [sel, setSp]);
  useEffect(() => { if (!sel && data?.items.length) setSel(data.items[0].id); }, [data, sel]);
  const c = data?.counts;
  return (
    <>
      <PageHeader title="Alerts & Cases" subtitle="Triage the alerts raised by the Response Agent. Investigate, add notes and record a human approve/reject decision. Every action is audited."
        actions={<div className="flex rounded-lg border border-line p-0.5 text-xs">{(["cases", "audit"] as const).map((v) => <button key={v} onClick={() => setView(v)} className={cx("rounded-md px-3 py-1.5 font-medium capitalize", view === v ? "bg-brand text-white" : "text-muted hover:text-fg")}>{v === "cases" ? "Cases" : "Audit log"}</button>)}</div>} />
      {view === "audit" ? <AuditTab /> : (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            {TABS.map(([k, l]) => (
              <button key={k} onClick={() => { setStatus(k); setPage(1); }} className={cx("rounded-full border px-3 py-1.5 text-xs font-medium transition", status === k ? "border-brand bg-brand/15 text-blue-400" : "border-line text-muted hover:text-fg")}>
                {l}{c && <span className="tabular ml-1.5 opacity-70">{k === "open" ? c.active : k === "" ? c.total : c.by_status[k as keyof typeof c.by_status]}</span>}</button>))}
            <select aria-label="Severity" className={`${inputCls} !w-auto`} value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}><option value="">Any severity</option><option value="high">High</option><option value="medium">Medium</option></select>
            <select aria-label="Sort" className={`${inputCls} !w-auto`} value={sort} onChange={(e) => setSort(e.target.value)}><option value="created_at">Newest</option><option value="score">Highest score</option><option value="amount">Largest amount</option></select>
            <div className="relative ml-auto min-w-[200px]"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" /><input aria-label="Search alerts" className={`${inputCls} pl-9`} placeholder="Search txn, customer, merchant" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} /></div>
          </div>
          {error && <ErrorBox message={error} retry={reload} />}
          <div className="grid gap-5 xl:grid-cols-[minmax(0,430px)_minmax(0,1fr)]">
            <Card pad={false}>
              {loading && !data ? <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-14" />)}</div> :
                data && data.items.length === 0 ? <Empty icon={<BellRing className="h-5 w-5" />} title="No alerts here" hint="Nothing matches the current filters. Run the simulator to create some." /> : (
                  <ul className="divide-y divide-line/60">
                    {data?.items.map((a) => (
                      <li key={a.id}><button onClick={() => setSel(a.id)} aria-current={sel === a.id} className={cx("flex w-full items-center gap-3 px-4 py-3 text-left transition", sel === a.id ? "bg-brand/10" : "hover:bg-line/30")}>
                        {a.severity === "high" && a.status !== "resolved" && <span className="h-2 w-2 shrink-0 animate-pulseRing rounded-full bg-bad" aria-label="high severity open" />}
                        <div className="min-w-0 flex-1"><div className="flex items-center gap-2 text-sm font-medium">#{a.id} <RiskBadge level={a.transaction?.risk_level ?? null} score={a.transaction?.risk_score} /></div>
                          <div className="mt-0.5 truncate text-xs text-muted">{a.transaction?.merchant} · {a.transaction?.customer_id} · {a.transaction && usd(a.transaction.amount, 0)}</div></div>
                        <div className="shrink-0 text-right"><Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge><div className="mt-1 text-[11px] text-muted">{relTime(a.created_at)}</div></div>
                      </button></li>))}
                  </ul>)}
              <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-xs text-muted"><span>{data?.total.toLocaleString() ?? 0} alerts</span>
                <div className="flex items-center gap-2"><Button size="sm" variant="outline" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} icon={<ChevronLeft className="h-3.5 w-3.5" />} /><span>{page}/{data?.pages ?? 1}</span>
                  <Button size="sm" variant="outline" aria-label="Next page" disabled={!data || page >= data.pages} onClick={() => setPage(page + 1)} icon={<ChevronRight className="h-3.5 w-3.5" />} /></div></div>
            </Card>
            <motion.div key={sel ?? "none"} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }}>
              {sel != null ? <CasePanel key={`${sel}-${dataVersion}`} id={sel} onChanged={reload} /> : <Card><Empty icon={<BellRing className="h-5 w-5" />} title="Select an alert" hint="Choose a case on the left to investigate." /></Card>}
            </motion.div>
          </div>
        </>
      )}
    </>
  );
}
