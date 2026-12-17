import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowRight, ArrowDownRight, ArrowUpRight, FlaskConical, Lock, Minus, Unlock, UserCheck } from "lucide-react";
import { api } from "../lib/api";
import { useApi, useDebounced } from "../lib/hooks";
import { ACTION_LABEL, ACTION_TONE, usd } from "../lib/format";
import type { Customer, Txn, WhatIfParams, WhatIfResult } from "../lib/types";
import { Badge, Button, Card, ErrorBox, Field, FactorBars, PageHeader, RiskBadge, ScoreRing, Spinner, cx, inputCls } from "../components/ui";

const CATS = ["groceries", "restaurants", "shopping", "electronics", "jewelry", "transport", "utilities", "travel", "crypto_exchange", "gambling", "gift_cards", "money_transfer", "cash_withdrawal"];
const DEFAULT: Omit<WhatIfParams, "customer_id"> = { amount: 150, transaction_type: "purchase", merchant_category: "shopping", location_mode: "home", hour: 14, beneficiary_mode: "none", recent_10m: 0, failed_24h: 0 };
const PRESETS: { name: string; p: Partial<WhatIfParams> }[] = [
  { name: "Everyday purchase", p: { ...DEFAULT } },
  { name: "Large transfer, new payee", p: { amount: 6000, transaction_type: "transfer", beneficiary_mode: "new", hour: 14, location_mode: "home" } },
  { name: "Takeover-like pattern", p: { amount: 9000, transaction_type: "transfer", beneficiary_mode: "new", location_mode: "foreign", hour: 3, failed_24h: 3 } },
  { name: "Card-testing burst", p: { amount: 90, transaction_type: "purchase", merchant_category: "gift_cards", recent_10m: 5 } },
];
const logToAmt = (v: number) => Math.round(Math.exp(v));
const amtToLog = (a: number) => Math.log(Math.max(1, a));

function Compare({ base, mod }: { base: WhatIfResult | null; mod: WhatIfResult }) {
  const delta = base ? mod.score - base.score : 0;
  return (
    <div className="flex flex-wrap items-center justify-center gap-6">
      {base && <><div className="text-center"><div className="mb-1 text-[11px] uppercase tracking-wide text-muted">Baseline</div><ScoreRing score={base.score} level={base.level} size={104} /><div className="mt-1"><RiskBadge level={base.level} /></div></div>
        <div className="flex flex-col items-center gap-1"><ArrowRight className="h-5 w-5 text-muted" />
          <span className={cx("tabular flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-semibold", delta > 0.05 ? "bg-bad/15 text-red-400" : delta < -0.05 ? "bg-ok/15 text-emerald-400" : "bg-line text-muted")}>
            {delta > 0.05 ? <ArrowUpRight className="h-3 w-3" /> : delta < -0.05 ? <ArrowDownRight className="h-3 w-3" /> : <Minus className="h-3 w-3" />}{delta > 0 ? "+" : ""}{delta.toFixed(1)}</span></div></>}
      <div className="text-center"><div className="mb-1 text-[11px] uppercase tracking-wide text-muted">{base ? "Modified" : "Current"}</div><ScoreRing score={mod.score} level={mod.level} size={base ? 104 : 132} /><div className="mt-1"><RiskBadge level={mod.level} /></div></div>
    </div>
  );
}

export default function ScenarioLab() {
  const [sp] = useSearchParams();
  const { data: customers } = useApi<Customer[]>("/api/customers?limit=200");
  const [p, setP] = useState<WhatIfParams | null>(null);
  const [baseline, setBaseline] = useState<WhatIfParams | null>(null);
  const [out, setOut] = useState<{ modified: WhatIfResult; baseline: WhatIfResult | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const loadedTxn = useRef<string | null>(null);
  const dp = useDebounced(p, 250);

  useEffect(() => { if (!p && customers?.length && !sp.get("txn")) setP({ customer_id: customers[0].id, ...DEFAULT }); }, [customers, p, sp]);

  // Prefill from a stored transaction: /scenario-lab?txn=TXN-000123
  useEffect(() => {
    const id = sp.get("txn");
    if (!id || loadedTxn.current === id) return;
    loadedTxn.current = id;
    api.get<{ transaction: Txn; customer: { home_city: string; home_country: string } }>(`/api/transactions/${id}`).then(({ transaction: t, customer: c }) => {
      const f = (t.analysis?.features ?? {}) as Record<string, number>;
      const np: WhatIfParams = {
        customer_id: t.customer_id, amount: t.amount, transaction_type: t.transaction_type,
        merchant_category: CATS.includes(t.merchant_category) ? t.merchant_category : "shopping",
        location_mode: t.country !== c.home_country ? "foreign" : t.location !== c.home_city ? "other_domestic" : "home",
        hour: new Date(t.timestamp + "Z").getUTCHours(), beneficiary_mode: t.transaction_type === "transfer" ? (f.new_beneficiary ? "new" : "known") : "none",
        recent_10m: Math.min(15, f.burst_10m ?? 0), failed_24h: Math.min(8, f.failed_24h ?? 0),
      };
      setP(np); setBaseline(np);
    }).catch((e) => setErr(e.message));
  }, [sp]);

  useEffect(() => {
    if (!dp) return;
    let live = true;
    setBusy(true);
    api.post<{ modified: WhatIfResult; baseline: WhatIfResult | null }>("/api/whatif", { params: dp, baseline }).then((r) => { if (live) { setOut(r); setErr(null); } })
      .catch((e) => live && setErr(e.message)).finally(() => live && setBusy(false));
    return () => { live = false; };
  }, [dp, baseline]);

  if (!p) return err ? <ErrorBox message={err} /> : <Spinner />;
  const set = <K extends keyof WhatIfParams>(k: K, v: WhatIfParams[K]) => setP({ ...p, [k]: v });
  const m = out?.modified;
  const lim = m?.counterfactuals.amount_limits;
  return (
    <>
      <PageHeader title="Risk Scenario Lab" subtitle="What-if analysis. Change a transaction's parameters and see the score, risk level and recommended action change instantly, with counterfactual advice on what would lower the risk. Nothing is saved."
        actions={<>
          {baseline ? <Button variant="outline" icon={<Unlock className="h-4 w-4" />} onClick={() => setBaseline(null)}>Clear baseline</Button> : <Button variant="outline" icon={<Lock className="h-4 w-4" />} onClick={() => setBaseline(p)}>Lock as baseline</Button>}
        </>} />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Card title="Transaction parameters" icon={<FlaskConical className="h-4 w-4" />}>
          <div className="mb-4 flex flex-wrap gap-1.5">{PRESETS.map((x) => <button key={x.name} onClick={() => setP({ ...p, ...DEFAULT, ...x.p })} className="rounded-full border border-line px-2.5 py-1 text-[11px] text-muted transition hover:border-brand hover:text-fg">{x.name}</button>)}</div>
          <div className="space-y-4">
            <Field label="Customer"><select className={inputCls} aria-label="Customer" value={p.customer_id} onChange={(e) => set("customer_id", e.target.value)}>{customers?.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.name} · {c.home_city}</option>)}</select></Field>
            <Field label={`Amount: ${usd(p.amount, 0)}`}>
              <input type="range" aria-label="Amount slider" className="w-full accent-brand" min={Math.log(5)} max={Math.log(50000)} step="0.01" value={amtToLog(p.amount)} onChange={(e) => set("amount", logToAmt(Number(e.target.value)))} />
              <input type="number" aria-label="Amount" min="1" max="1000000" className={`${inputCls} mt-1`} value={p.amount} onChange={(e) => set("amount", Math.max(1, Number(e.target.value) || 1))} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Type"><select className={inputCls} value={p.transaction_type} onChange={(e) => set("transaction_type", e.target.value)}>{["purchase", "transfer", "bill_payment", "withdrawal"].map((t) => <option key={t}>{t}</option>)}</select></Field>
              <Field label="Merchant category"><select className={inputCls} disabled={p.transaction_type === "transfer"} value={p.merchant_category} onChange={(e) => set("merchant_category", e.target.value)}>{CATS.map((t) => <option key={t}>{t}</option>)}</select></Field>
              <Field label="Location"><select className={inputCls} value={p.location_mode} onChange={(e) => set("location_mode", e.target.value as WhatIfParams["location_mode"])}><option value="home">Home city</option><option value="other_domestic">Other city, home country</option><option value="foreign">Abroad (never used)</option></select></Field>
              <Field label="Beneficiary"><select className={inputCls} disabled={p.transaction_type !== "transfer"} value={p.beneficiary_mode} onChange={(e) => set("beneficiary_mode", e.target.value as WhatIfParams["beneficiary_mode"])}><option value="none">n/a</option><option value="known">Known payee</option><option value="new">New payee</option></select></Field>
            </div>
            <Field label={`Hour of day: ${String(p.hour).padStart(2, "0")}:30`}><input type="range" aria-label="Hour" className="w-full accent-brand" min="0" max="23" value={p.hour} onChange={(e) => set("hour", Number(e.target.value))} /></Field>
            <Field label={`Other transactions in last 10 minutes: ${p.recent_10m}`}><input type="range" aria-label="Recent transactions" className="w-full accent-brand" min="0" max="10" value={p.recent_10m} onChange={(e) => set("recent_10m", Number(e.target.value))} /></Field>
            <Field label={`Failed attempts in last 24h: ${p.failed_24h}`}><input type="range" aria-label="Failed attempts" className="w-full accent-brand" min="0" max="6" value={p.failed_24h} onChange={(e) => set("failed_24h", Number(e.target.value))} /></Field>
          </div>
        </Card>

        <div className="space-y-5">
          {err && <ErrorBox message={err} />}
          {!m ? <Spinner label="Scoring..." /> : (
            <>
              <Card title="Risk outcome" action={busy ? <Badge tone="info">recalculating</Badge> : baseline ? <Badge tone="brand"><Lock className="h-3 w-3" />baseline locked</Badge> : undefined}>
                <Compare base={out?.baseline ?? null} mod={m} />
                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl bg-line/40 p-3"><div className="text-[11px] uppercase tracking-wide text-muted">Recommended action</div>
                    <div className="mt-1 flex flex-wrap items-center gap-2"><Badge tone={ACTION_TONE[m.action.action]}>{ACTION_LABEL[m.action.action]}</Badge>
                      {out?.baseline && out.baseline.action.action !== m.action.action && <span className="text-xs text-muted">was {ACTION_LABEL[out.baseline.action.action]}</span>}</div>
                    {m.action.requires_human_approval && <p className="mt-2 flex items-center gap-1 text-[11px] text-amber-500"><UserCheck className="h-3 w-3" />Human approval required</p>}</div>
                  <div className="rounded-xl bg-line/40 p-3 text-xs text-muted"><div className="text-[11px] uppercase tracking-wide">Customer baseline</div>
                    <p className="mt-1">Typical amount for this type ≈ <b className="text-fg">{usd(m.profile.baseline_mean, 0)}</b> from {m.profile.history_size} earlier transactions.</p></div>
                </div>
                <p className="mt-4 text-sm leading-relaxed">{m.explanation}</p>
              </Card>
              <div className="grid gap-5 lg:grid-cols-2">
                <Card title="Factor contributions"><FactorBars factors={m.factors} max={Math.max(30, ...m.factors.map((f) => f.points))} /></Card>
                <Card title="Counterfactuals: how to lower the risk" subtitle="One change at a time; anomaly-model component held constant">
                  {m.counterfactuals.changes.length === 0 ? <p className="text-sm text-muted">Already low risk: nothing needs to change.</p> : (
                    <ul className="space-y-2.5 text-sm">{m.counterfactuals.changes.map((c) => (
                      <li key={c.change} className="flex items-start justify-between gap-3"><span>{c.change}</span><span className="tabular shrink-0 text-xs"><b>{c.new_score.toFixed(0)}</b> <span className="text-ok">({c.delta.toFixed(0)})</span></span></li>))}</ul>)}
                  {lim && (
                    <p className="mt-3 rounded-lg bg-line/40 p-2.5 text-xs text-muted">
                      {lim.below_medium != null ? <>Amount stays <b className="text-fg">below Medium</b> up to ≈ <b className="text-fg">{usd(lim.below_medium, 0)}</b>. </> : <>Amount alone cannot bring this below Medium. </>}
                      {lim.below_high != null ? <>Stays below High up to ≈ <b className="text-fg">{usd(lim.below_high, 0)}</b>.</> : <>Amount alone cannot bring this below High.</>}</p>)}
                </Card>
              </div>
              <p className="text-[11px] text-muted">Scenario scores use the customer's current behavioural profile and may differ slightly from stored historical scores. Risk scores are indicators, not fraud probabilities.</p>
            </>
          )}
        </div>
      </div>
    </>
  );
}
