import { useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { BellRing, Download, FlaskConical, RefreshCw, ShieldAlert, UserCheck, X } from "lucide-react";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ACTION_LABEL, ACTION_TONE, dt, title, usd } from "../lib/format";
import type { AgentRunInfo, Alert, Txn } from "../lib/types";
import { AgentTimeline, Badge, Button, Card, ErrorBox, FactorBars, RiskBadge, ScoreRing, SourceBadge, Spinner } from "./ui";

interface Detail {
  transaction: Txn; customer: { id: string; name: string; segment: string; home_city: string; home_country: string } | null;
  alert: Alert | null; agent_run: AgentRunInfo | null; recent_activity: Txn[];
}

function Body({ id }: { id: string }) {
  const { data, error, loading, reload } = useApi<Detail>(`/api/transactions/${id}`);
  const { bump } = useApp();
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  if (loading && !data) return <Spinner label="Loading analysis..." />;
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!data) return null;
  const t = data.transaction;
  const a = t.analysis ?? {};
  const act = a.action;
  const cf = a.counterfactuals;
  const rerun = async () => {
    setBusy(true);
    try { await api.post(`/api/transactions/${t.id}/analyze`); toast("success", "Re-analysis complete. Audit log updated."); bump(); reload(); }
    catch (e) { toast("error", (e as Error).message); } finally { setBusy(false); }
  };
  const dl = (fmt: string) => api.download(`/api/reports/transaction/${t.id}?format=${fmt}`, `${t.id}.${fmt}`).catch((e) => toast("error", e.message));
  return (
    <div className="space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-5">
        {t.risk_score != null && t.risk_level && <ScoreRing score={t.risk_score} level={t.risk_level} />}
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2"><RiskBadge level={t.risk_level} />{t.status === "failed" && <Badge tone="bad">failed attempt</Badge>}<Badge>{t.source}</Badge></div>
          <div className="tabular text-2xl font-semibold">{usd(t.amount)} <span className="text-sm font-normal text-muted">{title(t.transaction_type)}</span></div>
          <div className="text-xs text-muted">{t.merchant} · {t.location}, {t.country}</div>
          <div className="text-xs text-muted">{dt(t.timestamp)} · {data.customer?.name} ({t.customer_id})</div>
          {t.beneficiary && <div className="text-xs text-muted">Beneficiary: <span className="font-mono text-fg">{t.beneficiary}</span></div>}
          {t.is_synthetic_anomaly != null && <div className="text-[11px] text-muted">Synthetic ground-truth label: {t.is_synthetic_anomaly ? `anomaly (${t.anomaly_type})` : "normal"}</div>}
        </div>
      </div>

      <Card title="Why this score" action={<SourceBadge source={a.explanation_source ?? "local"} />} pad>
        <p className="text-sm leading-relaxed">{t.explanation}</p>
        <p className="mt-3 text-[11px] text-muted">Rule points {t.rule_points?.toFixed(1)} + anomaly model {a.ml_points?.toFixed(1) ?? 0} (model score {t.ml_score?.toFixed(0)}/100 × 0.25). Total capped at 100.</p>
      </Card>

      <Card title="Contribution of each risk factor" subtitle="Points added to the 0-100 score, with the evidence behind each">
        <FactorBars factors={t.factors ?? []} />
      </Card>

      {act && (
        <Card title="Recommended action" icon={<ShieldAlert className="h-4 w-4" />} action={<Badge tone={ACTION_TONE[act.action] ?? "info"}>{ACTION_LABEL[act.action] ?? act.label}</Badge>}>
          <p className="text-sm">{act.rationale}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-muted">{act.next_steps.map((s) => <li key={s}>{s}</li>)}</ul>
          {act.requires_human_approval && <p className="mt-3 flex items-center gap-1.5 text-xs text-amber-500"><UserCheck className="h-3.5 w-3.5" />Human approval required. No real payment is held or released by this prototype.</p>}
        </Card>
      )}

      {cf && (cf.changes.length > 0 || cf.amount_limits) && (
        <Card title="What would change the outcome" subtitle="Counterfactuals: one change at a time (anomaly-model component held constant)">
          <ul className="space-y-2 text-sm">
            {cf.changes.map((c) => (
              <li key={c.change} className="flex items-start justify-between gap-3"><span>{c.change}</span>
                <span className="tabular shrink-0 text-xs text-muted">→ <b className="text-fg">{c.new_score.toFixed(0)}</b> ({c.new_level})</span></li>
            ))}
          </ul>
          {cf.amount_limits && (
            <p className="mt-3 rounded-lg bg-line/40 p-2.5 text-xs text-muted">
              {cf.amount_limits.below_medium != null ? <>Amount would stay <b className="text-fg">below Medium</b> up to about <b className="text-fg">{usd(cf.amount_limits.below_medium)}</b>. </> : <>No amount alone brings this below Medium. </>}
              {cf.amount_limits.below_high != null ? <>It would stay below High up to about <b className="text-fg">{usd(cf.amount_limits.below_high)}</b>.</> : <>No amount alone brings this below High.</>}
            </p>
          )}
        </Card>
      )}

      {data.agent_run && <Card title="Agent execution" subtitle={`Pipeline finished in ${data.agent_run.total_ms.toFixed(1)} ms · trigger: ${data.agent_run.trigger}`}><AgentTimeline steps={data.agent_run.steps} /></Card>}

      {a.limitations && <Card title="Model limitations"><ul className="list-disc space-y-1 pl-5 text-xs text-muted">{a.limitations.map((l) => <li key={l}>{l}</li>)}</ul></Card>}

      {data.recent_activity.length > 0 && (
        <Card title="Customer's previous activity" pad={false}>
          <table className="w-full text-xs"><tbody>
            {data.recent_activity.map((r) => (
              <tr key={r.id} className="border-b border-line/60 last:border-0"><td className="px-4 py-2 text-muted">{dt(r.timestamp)}</td><td className="px-2">{r.merchant}</td>
                <td className="tabular px-2 text-right">{usd(r.amount)}</td><td className="px-4 text-right"><RiskBadge level={r.risk_level} /></td></tr>
            ))}
          </tbody></table>
        </Card>
      )}

      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {data.alert && <Link to={`/alerts?alert=${data.alert.id}`}><Button size="sm" icon={<BellRing className="h-3.5 w-3.5" />}>Open case #{data.alert.id} ({data.alert.status})</Button></Link>}
        <Link to={`/scenario-lab?txn=${t.id}`}><Button size="sm" variant="outline" icon={<FlaskConical className="h-3.5 w-3.5" />}>Try in Scenario Lab</Button></Link>
        <Button size="sm" variant="outline" loading={busy} icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={rerun}>Re-run agents</Button>
        <Button size="sm" variant="ghost" icon={<Download className="h-3.5 w-3.5" />} onClick={() => dl("pdf")}>PDF</Button>
        <Button size="sm" variant="ghost" onClick={() => dl("md")}>Markdown</Button>
        <Button size="sm" variant="ghost" onClick={() => dl("json")}>JSON</Button>
      </div>
    </div>
  );
}

export function TransactionDrawer() {
  const { txnId, closeTxn } = useApp();
  return (
    <AnimatePresence>
      {txnId && (
        <motion.div className="fixed inset-0 z-[70]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" onClick={closeTxn} />
          <motion.aside role="dialog" aria-modal="true" aria-label={`Transaction ${txnId} analysis`} initial={{ x: 560 }} animate={{ x: 0 }} exit={{ x: 560 }} transition={{ type: "spring", damping: 30, stiffness: 300 }}
            className="absolute inset-y-0 right-0 flex w-full max-w-xl flex-col border-l border-line bg-bg shadow-2xl">
            <header className="flex items-center justify-between border-b border-line bg-panel px-5 py-3">
              <div><div className="text-[10px] uppercase tracking-widest text-muted">Transaction investigation</div><div className="font-mono text-sm font-semibold">{txnId}</div></div>
              <button aria-label="Close panel" onClick={closeTxn} className="rounded-lg p-1.5 text-muted hover:bg-line/50 hover:text-fg"><X className="h-5 w-5" /></button>
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto"><Body key={txnId} id={txnId} /></div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
