import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUpRight, Banknote, BellRing, Globe, Moon, Play, RotateCcw, ShieldAlert, ShoppingCart, SlidersHorizontal, UserCheck, UserPlus, Zap } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { ACTION_LABEL, ACTION_TONE, LEVEL_HEX, title, usd } from "../lib/format";
import type { AgentStep, AnalysisResult, Customer, Dashboard, Scenario } from "../lib/types";
import { AgentTimeline, Badge, Button, Card, ErrorBox, Field, FactorBars, PageHeader, RiskBadge, ScoreRing, SourceBadge, Spinner, cx, inputCls } from "../components/ui";

const ICONS: Record<string, React.ReactNode> = {
  "shopping-cart": <ShoppingCart className="h-5 w-5" />, banknote: <Banknote className="h-5 w-5" />, "arrow-up-right": <ArrowUpRight className="h-5 w-5" />, zap: <Zap className="h-5 w-5" />,
  "user-plus": <UserPlus className="h-5 w-5" />, globe: <Globe className="h-5 w-5" />, moon: <Moon className="h-5 w-5" />, "shield-alert": <ShieldAlert className="h-5 w-5" />, sliders: <SlidersHorizontal className="h-5 w-5" />,
};
const AGENT_DEFS = [
  ["Detection Agent", "Builds behavioural features, runs the anomaly model, detects signals."],
  ["Risk Assessment Agent", "Weighs signals with transparent rules and assigns the 0-100 score."],
  ["Explanation Agent", "Writes a grounded explanation with evidence and counterfactuals."],
  ["Response Agent", "Recommends an action. High-impact actions need human approval."],
];
const placeholder: AgentStep[] = AGENT_DEFS.map(([agent, role]) => ({ agent, role, status: "pending", duration_ms: 0, summary: "", output: {} }));
const EXP_TONE: Record<string, "ok" | "warn" | "bad" | "neutral"> = { low: "ok", medium: "warn", high: "bad", varies: "neutral" };
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

interface SimResponse { scenario: Scenario; customer: { id: string; name: string; home_city: string; home_country: string; segment: string }; runs: AnalysisResult[] }
interface Delta { label: string; before: number; after: number }

export default function Simulator() {
  const { data: sc, error, loading } = useApi<{ scenarios: Scenario[] }>("/api/simulator/scenarios");
  const { data: customers } = useApi<Customer[]>("/api/customers?limit=200");
  const { data: dash } = useApi<Dashboard>("/api/dashboard", 6000);
  const { bump, openTxn, analyst } = useApp();
  const { toast } = useToast();
  const [sel, setSel] = useState("account_takeover");
  const [customer, setCustomer] = useState("");
  const [ov, setOv] = useState({ amount: "", merchant: "", location: "", country: "", transaction_type: "", beneficiary: "" });
  const [phase, setPhase] = useState<"idle" | "running" | "done">("idle");
  const [running, setRunning] = useState<number | undefined>(undefined);
  const [completed, setCompleted] = useState(0);
  const [res, setRes] = useState<SimResponse | null>(null);
  const [pick, setPick] = useState(0);
  const [deltas, setDeltas] = useState<Delta[]>([]);
  const scenario = sc?.scenarios.find((s) => s.id === sel);
  const isCustom = sel === "custom";

  const run = async () => {
    const before = dash?.kpis;
    setPhase("running"); setRes(null); setCompleted(0); setDeltas([]); setPick(0);
    const body: Record<string, unknown> = { scenario: sel, analyst };
    if (customer) body.customer_id = customer;
    const o: Record<string, unknown> = {};
    if (ov.amount) o.amount = Number(ov.amount);
    (["merchant", "location", "country", "transaction_type", "beneficiary"] as const).forEach((k) => ov[k] && (o[k] = ov[k]));
    body.overrides = o;
    try {
      const pending = api.post<SimResponse>("/api/simulator/run", body);
      pending.catch(() => undefined);
      for (let i = 0; i < 4; i++) { setRunning(i); await sleep(620); setCompleted(i + 1); }
      setRunning(undefined);
      const r = await pending;
      setRes(r); setPick(r.runs.length - 1); setPhase("done"); bump();
      const after = (await api.get<Dashboard>("/api/dashboard")).kpis;
      if (before) setDeltas([
        { label: "Transactions analysed", before: before.total_transactions, after: after.total_transactions },
        { label: "High-risk", before: before.high, after: after.high }, { label: "Medium-risk", before: before.medium, after: after.medium },
        { label: "Active alerts", before: before.active_alerts, after: after.active_alerts },
      ]);
      const last = r.runs[r.runs.length - 1].transaction;
      toast(last.risk_level === "high" ? "error" : "success", `${r.runs.length} transaction${r.runs.length > 1 ? "s" : ""} analysed. Final risk: ${last.risk_level} (${last.risk_score?.toFixed(0)}). Dashboard updated.`);
    } catch (e) {
      setPhase("idle"); setRunning(undefined); setCompleted(0);
      toast("error", (e as Error).message);
    }
  };

  const cur = res?.runs[pick];
  const steps = useMemo(() => cur?.agent_run.steps ?? placeholder, [cur]);
  const reset = () => { setPhase("idle"); setRes(null); setCompleted(0); setDeltas([]); };

  if (loading) return <Spinner />;
  if (error) return <ErrorBox message={error} />;
  return (
    <>
      <PageHeader title="Live Transaction Simulator" subtitle="Pick a scenario, customise it, and watch the four agents analyse it in real time. The dashboard, alerts and audit log update automatically." />
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[["Transactions analysed", dash?.kpis.total_transactions], ["High-risk", dash?.kpis.high], ["Open alerts", dash?.kpis.active_alerts], ["High-severity open", dash?.kpis.high_alerts_open]].map(([l, v]) => (
          <div key={l as string} className="rounded-xl border border-line bg-card/70 px-4 py-2.5"><div className="text-[11px] text-muted">{l}</div><div className="tabular text-lg font-semibold">{v == null ? "-" : (v as number).toLocaleString()}</div></div>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="space-y-5">
          <Card title="1. Choose a scenario">
            <div className="grid gap-2.5 sm:grid-cols-2">
              {sc?.scenarios.map((s) => (
                <button key={s.id} onClick={() => setSel(s.id)} aria-pressed={sel === s.id}
                  className={cx("flex items-start gap-3 rounded-xl border p-3 text-left transition", sel === s.id ? "border-brand bg-brand/10 shadow-glow" : "border-line hover:border-brand/50 hover:bg-line/30")}>
                  <span className={cx("mt-0.5 rounded-lg p-2", sel === s.id ? "bg-brand text-white" : "bg-line/60 text-muted")}>{ICONS[s.icon]}</span>
                  <span className="min-w-0"><span className="flex items-center gap-2 text-sm font-medium">{s.name}<Badge tone={EXP_TONE[s.expected] ?? "neutral"}>{s.expected}</Badge></span>
                    <span className="mt-0.5 block text-[11px] leading-snug text-muted">{s.description}</span>{s.transactions > 1 && <span className="mt-1 block text-[11px] text-cyan">{s.transactions} transactions in sequence</span>}</span>
                </button>
              ))}
            </div>
          </Card>
          <Card title="2. Customise (optional)" subtitle="Leave a field blank to use the scenario's own value. Overrides apply to the final transaction.">
            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2"><Field label="Customer"><select className={inputCls} value={customer} onChange={(e) => setCustomer(e.target.value)} aria-label="Customer">
                <option value="">Auto-select a suitable synthetic customer</option>{customers?.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.name} · {c.home_city} ({c.transactions} txns)</option>)}</select></Field></div>
              <Field label="Amount (USD)"><input className={inputCls} type="number" min="0.01" placeholder={isCustom ? "100" : "scenario default"} value={ov.amount} onChange={(e) => setOv({ ...ov, amount: e.target.value })} /></Field>
              <Field label="Transaction type"><select className={inputCls} value={ov.transaction_type} onChange={(e) => setOv({ ...ov, transaction_type: e.target.value })}><option value="">scenario default</option>{["purchase", "transfer", "bill_payment", "withdrawal", "salary"].map((t) => <option key={t} value={t}>{title(t)}</option>)}</select></Field>
              <Field label="Merchant"><input className={inputCls} maxLength={120} placeholder="scenario default" value={ov.merchant} onChange={(e) => setOv({ ...ov, merchant: e.target.value })} /></Field>
              <Field label="Beneficiary (transfers)"><input className={inputCls} maxLength={60} placeholder="e.g. BEN-9999 (new)" value={ov.beneficiary} onChange={(e) => setOv({ ...ov, beneficiary: e.target.value })} /></Field>
              <Field label="City"><input className={inputCls} placeholder="customer's home city" value={ov.location} onChange={(e) => setOv({ ...ov, location: e.target.value })} /></Field>
              <Field label="Country"><input className={inputCls} placeholder="customer's home country" value={ov.country} onChange={(e) => setOv({ ...ov, country: e.target.value })} /></Field>
            </div>
            <div className="mt-4 flex items-center gap-3">
              <Button onClick={run} loading={phase === "running"} icon={<Play className="h-4 w-4" />} disabled={!scenario}>Submit {scenario?.transactions && scenario.transactions > 1 ? `${scenario.transactions} transactions` : "transaction"}</Button>
              {phase === "done" && <Button variant="ghost" icon={<RotateCcw className="h-4 w-4" />} onClick={reset}>Clear result</Button>}
              <span className="text-[11px] text-muted">Runs are saved to the database and audit log (synthetic data only).</span>
            </div>
          </Card>
        </div>

        <div className="space-y-5">
          <Card title="3. Agent execution" subtitle={cur ? `Customer ${res?.customer.name} (${res?.customer.id}) · real compute time ${cur.agent_run.total_ms.toFixed(1)} ms` : "Waiting for a transaction"}>
            {phase === "idle" ? <p className="py-6 text-center text-sm text-muted">Choose a scenario and press <b className="text-fg">Submit</b>. The agents will run in order: Detection → Risk Assessment → Explanation → Response.</p>
              : <AgentTimeline steps={steps} upTo={completed} running={running} />}
          </Card>

          <AnimatePresence>
            {phase === "done" && res && cur && (
              <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
                {res.runs.length > 1 && (
                  <Card title="Transaction sequence" subtitle="Risk escalates as the pattern builds. Click one to inspect.">
                    <div className="flex items-end gap-2">
                      {res.runs.map((r, i) => (
                        <button key={r.transaction.id} onClick={() => setPick(i)} aria-label={`Transaction ${i + 1}, score ${r.transaction.risk_score}`} className={cx("flex flex-1 flex-col items-center gap-1 rounded-lg border p-2 transition", pick === i ? "border-brand bg-brand/10" : "border-line hover:bg-line/30")}>
                          <div className="flex h-16 w-full items-end"><motion.div className="w-full rounded-t" style={{ background: LEVEL_HEX[r.transaction.risk_level ?? "low"] }} initial={{ height: 0 }} animate={{ height: `${Math.max(6, r.transaction.risk_score ?? 0)}%` }} transition={{ delay: i * 0.12 }} /></div>
                          <span className="tabular text-xs font-semibold">{r.transaction.risk_score?.toFixed(0)}</span>
                          <span className="text-[10px] text-muted">{r.transaction.status === "failed" ? "failed" : usd(r.transaction.amount, 0)}</span>
                        </button>
                      ))}
                    </div>
                  </Card>
                )}
                <Card title="4. Result" action={<Button size="sm" variant="outline" onClick={() => openTxn(cur.transaction.id)}>Full analysis</Button>}>
                  <div className="flex flex-wrap items-center gap-5">
                    <ScoreRing score={cur.transaction.risk_score ?? 0} level={cur.transaction.risk_level ?? "low"} />
                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex flex-wrap items-center gap-2"><RiskBadge level={cur.transaction.risk_level} /><Badge tone={ACTION_TONE[cur.action.action]}>{ACTION_LABEL[cur.action.action]}</Badge>
                        {cur.action.requires_human_approval && <Badge tone="warn"><UserCheck className="h-3 w-3" />Human approval required</Badge>}<SourceBadge source={cur.explanation.source} /></div>
                      <div className="tabular text-xl font-semibold">{usd(cur.transaction.amount)} <span className="text-sm font-normal text-muted">{title(cur.transaction.transaction_type)} · {cur.transaction.merchant} · {cur.transaction.location}</span></div>
                      <p className="text-sm leading-relaxed">{cur.explanation.text}</p>
                    </div>
                  </div>
                  <div className="mt-4 border-t border-line pt-4"><FactorBars factors={cur.transaction.factors ?? []} /></div>
                  {cur.alert && <Link to={`/alerts?alert=${cur.alert.id}`} className="mt-4 flex items-center gap-2 rounded-lg border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-amber-500 hover:bg-warn/20"><BellRing className="h-4 w-4" />Alert #{cur.alert.id} created ({cur.alert.severity} severity, pending). Open the case to approve or reject.</Link>}
                </Card>
                {deltas.length > 0 && (
                  <Card title="Dashboard updated automatically" subtitle="Live values before and after this run">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      {deltas.map((d) => <div key={d.label} className="rounded-lg bg-line/40 p-2.5"><div className="text-[11px] text-muted">{d.label}</div><div className="tabular text-sm font-semibold">{d.before.toLocaleString()} → {d.after.toLocaleString()} {d.after !== d.before && <span className="text-ok">(+{d.after - d.before})</span>}</div></div>)}
                    </div>
                  </Card>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
