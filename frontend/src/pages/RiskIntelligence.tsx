import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Brain, ShieldCheck } from "lucide-react";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { levelOf, LEVEL_HEX, pct, title } from "../lib/format";
import type { Intel } from "../lib/types";
import { COLORS, tooltipLabel, tooltipStyle } from "../components/charts";
import { Badge, Card, Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";

const axis = { stroke: "rgb(var(--muted))", fontSize: 11, tickLine: false, axisLine: false } as const;

export default function RiskIntelligence() {
  const { dataVersion } = useApp();
  const { data, error, reload } = useApi<Intel>(`/api/analytics/risk-intelligence?v=${dataVersion}`);
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!data) return <Spinner />;
  const ev = data.evaluation;
  return (
    <>
      <PageHeader title="Risk Intelligence" subtitle="Where risk concentrates: by factor, category, hour and customer, plus how the detection model was evaluated on held-out synthetic data." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Most common risk factors" subtitle="Share of flagged transactions (score 30 or more) where each factor fired">
          <div className="h-72"><ResponsiveContainer><BarChart data={data.factors.slice(0, 9)} layout="vertical" margin={{ left: 10, right: 20 }}>
            <CartesianGrid horizontal={false} stroke="rgb(var(--line))" /><XAxis type="number" {...axis} tickFormatter={(v) => `${v}%`} /><YAxis type="category" dataKey="label" width={150} {...axis} />
            <Tooltip contentStyle={tooltipStyle} labelStyle={tooltipLabel} formatter={(v: number) => [`${v}%`, "of flagged"]} />
            <Bar dataKey="share_of_flagged" fill={COLORS.brand} radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>
        </Card>
        <Card title="Risk by hour of day" subtitle="Average risk score per hour (UTC)">
          <div className="h-72"><ResponsiveContainer><BarChart data={data.by_hour}>
            <CartesianGrid vertical={false} stroke="rgb(var(--line))" /><XAxis dataKey="hour" {...axis} /><YAxis {...axis} />
            <Tooltip contentStyle={tooltipStyle} labelStyle={tooltipLabel} labelFormatter={(h) => `${String(h).padStart(2, "0")}:00`} formatter={(v: number, _n, p) => [`${v} (${p.payload.flagged} flagged of ${p.payload.transactions})`, "avg score"]} />
            <Bar dataKey="avg_score" radius={[4, 4, 0, 0]}>{data.by_hour.map((h) => <Cell key={h.hour} fill={LEVEL_HEX[levelOf(h.avg_score * 3)]} />)}</Bar></BarChart></ResponsiveContainer></div>
        </Card>
        <Card title="Risk by merchant category" subtitle="Flagged transactions per category">
          <div className="h-72"><ResponsiveContainer><BarChart data={data.by_category.slice(0, 10)} layout="vertical" margin={{ left: 10, right: 20 }}>
            <CartesianGrid horizontal={false} stroke="rgb(var(--line))" /><XAxis type="number" {...axis} /><YAxis type="category" dataKey="category" width={110} {...axis} tickFormatter={title} />
            <Tooltip contentStyle={tooltipStyle} labelStyle={tooltipLabel} formatter={(v: number, n) => [v, n === "flagged" ? "flagged" : n]} /><Bar dataKey="flagged" fill={COLORS.medium} radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>
        </Card>
        <Card title="Customers to watch" subtitle="Ranked by high-risk transactions, then flagged count" pad={false}>
          <table className="w-full text-sm"><thead className="border-b border-line text-left text-xs text-muted"><tr><th className="px-4 py-2">Customer</th><th>Txns</th><th>Flagged</th><th>High</th><th>Avg</th></tr></thead>
            <tbody>{data.top_customers.slice(0, 8).map((c) => <tr key={c.customer_id} className="border-b border-line/50"><td className="px-4 py-2"><div className="font-medium">{c.name}</div><div className="font-mono text-[11px] text-muted">{c.customer_id}</div></td><td className="tabular">{c.transactions}</td><td className="tabular">{c.flagged}</td><td className="tabular">{c.high}</td><td className="tabular">{c.avg_score.toFixed(1)}</td></tr>)}</tbody></table>
        </Card>
      </div>

      <h2 className="mb-3 mt-8 flex items-center gap-2 text-sm font-semibold"><Brain className="h-4 w-4 text-brand" />Detection model</h2>
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="How the score is built" className="lg:col-span-1">
          <p className="text-sm text-muted">{data.model.note}</p>
          <dl className="mt-3 grid grid-cols-2 gap-y-1.5 text-sm"><dt className="text-muted">Model</dt><dd>{data.model.type}</dd><dt className="text-muted">ML weight</dt><dd>{data.model.ml_weight}</dd><dt className="text-muted">Trained on</dt><dd>{data.model.trained_on?.toLocaleString() ?? "n/a"} txns</dd></dl>
          <p className="mt-3 text-[11px] text-muted">Features: {data.model.features.map((f) => title(f)).join(", ")}</p>
        </Card>
        <Card title="Offline evaluation (measured)" className="lg:col-span-2" subtitle={ev ? `Chronological split, test set ${ev.config.test_rows?.toLocaleString?.() ?? ""} rows, ${ev.config.test_positives ?? ""} labelled anomalies. Synthetic data only.` : undefined}>
          {!ev ? <Empty icon={<ShieldCheck className="h-5 w-5" />} title="No evaluation results found" hint="Run: python scripts/evaluate.py" /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm"><thead className="border-b border-line text-left text-xs text-muted"><tr><th className="py-2">System</th><th>Precision</th><th>Recall</th><th>F1</th><th>FPR</th><th>ROC-AUC</th><th>PR-AUC</th></tr></thead>
              <tbody>{ev.systems.map((s) => <tr key={s.name} className="border-b border-line/50"><td className="py-2 pr-2"><div className="font-medium">{s.name}</div><div className="text-[11px] text-muted">{s.threshold}</div></td>
                {[s.precision, s.recall, s.f1, s.fpr, s.roc_auc, s.pr_auc].map((v, i) => <td key={i} className="tabular">{v.toFixed(3)}</td>)}</tr>)}</tbody></table>
              <p className="mt-3 text-[11px] text-muted">Real numbers from scripts/evaluate.py. The synthetic labels come from the same generator that produced the data, so results are optimistic compared with real banking data. {ev.limitations[0]}</p></div>)}
        </Card>
      </div>
      {ev && <Card className="mt-5" title="Recall by injected anomaly type (hybrid, test split)">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{Object.entries(ev.hybrid_recall_by_anomaly_type_test).map(([k, v]) => (
          <div key={k} className="rounded-lg bg-line/40 p-3"><div className="flex items-center justify-between text-sm font-medium">{title(k)}<Badge tone="neutral">n={v.count}</Badge></div>
            <div className="mt-1 text-xs text-muted">Flagged (≥30): <b className="text-fg">{pct(v.recall_at_30 * 100, 0)}</b> · High (≥70): <b className="text-fg">{pct(v.recall_at_70 * 100, 0)}</b></div></div>))}</div>
        <p className="mt-3 text-[11px] text-muted">Subtle anomalies that look like normal behaviour are not detectable by design; this is shown rather than hidden.</p></Card>}
    </>
  );
}
