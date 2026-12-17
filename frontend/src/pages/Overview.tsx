import { Link } from "react-router-dom";
import { Area, Bar, CartesianGrid, Cell, ComposedChart, Legend, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, BarChart } from "recharts";
import { Activity, AlertTriangle, ArrowRight, BellRing, Bot, Cpu, DollarSign, Gauge, Layers, ShieldAlert, ShieldCheck, Sparkles, TrendingUp, Zap } from "lucide-react";
import { motion } from "framer-motion";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import type { Dashboard } from "../lib/types";
import { ACTION_LABEL, ACTION_TONE, dateOnly, LEVEL_HEX, num, relTime, usd, usdCompact } from "../lib/format";
import { Badge, Button, Card, Empty, ErrorBox, Kpi, RiskBadge, Skeleton, SourceBadge } from "../components/ui";
import { COLORS, tooltipLabel, tooltipStyle } from "../components/charts";

function Hero({ d }: { d: Dashboard | null }) {
  const agents = ["Detection", "Risk Assessment", "Explanation", "Response"];
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
      className="relative overflow-hidden rounded-3xl border border-brand/30 bg-gradient-to-br from-[#0b1f4d] via-[#0a1a3d] to-[#071127] p-6 text-white shadow-xl sm:p-8">
      <div className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-cyan/20 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 left-1/3 h-72 w-72 rounded-full bg-brand/25 blur-3xl" />
      <div className="relative grid gap-8 lg:grid-cols-[1.2fr_1fr] lg:items-center">
        <div>
          <Badge tone="info" className="mb-3"><ShieldCheck className="h-3 w-3" />Track 2 · AI Risk Manager</Badge>
          <h1 className="text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">Autonomous financial risk intelligence.<br /><span className="bg-gradient-to-r from-cyan to-blue-400 bg-clip-text text-transparent">Detect. Explain. Prevent.</span></h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-300">
            Four cooperating AI agents score every transaction, explain <i>why</i> in plain language, and recommend a proportionate action.
            Transparent rules plus an anomaly model, explainable by design. A human always makes the final call.
          </p>
          <div className="mt-5 flex flex-wrap gap-2.5">
            <Link to="/simulator"><Button icon={<Zap className="h-4 w-4" />}>Run a live attack simulation</Button></Link>
            <Link to="/copilot"><Button variant="outline" className="border-white/25 text-white hover:bg-white/10" icon={<Sparkles className="h-4 w-4" />}>Ask the AI Copilot</Button></Link>
            <Link to="/alerts"><Button variant="outline" className="border-white/25 text-white hover:bg-white/10" icon={<BellRing className="h-4 w-4" />}>Review open alerts</Button></Link>
          </div>
        </div>
        <div className="rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur">
          <div className="mb-3 text-[11px] uppercase tracking-widest text-slate-400">Live agent pipeline</div>
          <div className="flex flex-wrap items-center gap-1.5">
            {agents.map((a, i) => (
              <div key={a} className="flex items-center gap-1.5">
                <motion.div animate={{ boxShadow: ["0 0 0 0 rgba(34,211,238,0)", "0 0 0 6px rgba(34,211,238,.15)", "0 0 0 0 rgba(34,211,238,0)"] }} transition={{ duration: 2.4, delay: i * 0.5, repeat: Infinity }}
                  className="flex items-center gap-1.5 rounded-lg border border-cyan/30 bg-cyan/10 px-2.5 py-1.5 text-xs font-medium"><Bot className="h-3.5 w-3.5 text-cyan" />{a}</motion.div>
                {i < 3 && <ArrowRight className="h-3.5 w-3.5 text-slate-500" />}
              </div>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-3 gap-3 text-center">
            {[["Analysed", d ? num(d.kpis.total_transactions) : "-"], ["Open alerts", d ? num(d.kpis.active_alerts) : "-"], ["High severity", d ? num(d.kpis.high_alerts_open) : "-"]].map(([l, v]) => (
              <div key={l} className="rounded-xl bg-black/20 p-2.5"><div className="tabular text-lg font-semibold">{v}</div><div className="text-[10px] uppercase tracking-wide text-slate-400">{l}</div></div>
            ))}
          </div>
        </div>
      </div>
    </motion.div>
  );
}

export default function Overview() {
  const { openTxn } = useApp();
  const { data: d, error, loading, reload } = useApi<Dashboard>("/api/dashboard", 8000);
  const k = d?.kpis;
  const trend = (d?.trend ?? []).map((t) => ({ ...t, label: dateOnly(t.date) }));
  const levelName: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };
  return (
    <div className="space-y-6">
      <Hero d={d} />
      {error && <ErrorBox message={error} retry={reload} />}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {loading && !k ? Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-[104px]" />) : k && (<>
          <Kpi label="Transactions analysed" value={num(k.total_transactions)} icon={<Layers className="h-4 w-4" />} sub="Every one scored by the agents" />
          <Kpi label="Total transaction value" value={usdCompact(k.total_value)} icon={<DollarSign className="h-4 w-4" />} tone="cyan" sub="Outgoing, non-failed" hint={d?.definitions.value} />
          <Kpi label="High-risk transactions" value={num(k.high)} icon={<ShieldAlert className="h-4 w-4" />} tone="bad" sub={`${usdCompact(k.high_value)} high-risk value`} />
          <Kpi label="Medium-risk transactions" value={num(k.medium)} icon={<AlertTriangle className="h-4 w-4" />} tone="warn" sub="Verification or review" />
          <Kpi label="Low-risk transactions" value={num(k.low)} icon={<ShieldCheck className="h-4 w-4" />} tone="ok" sub={`${((k.low / Math.max(1, k.total_transactions)) * 100).toFixed(1)}% of volume`} />
          <Kpi label="Value at risk (open alerts)" value={usdCompact(k.open_exposure)} icon={<TrendingUp className="h-4 w-4" />} tone="bad" sub={`Flagged total ${usdCompact(k.flagged_value)}`} hint={d?.definitions.open_exposure} />
          <Kpi label="Average risk score" value={k.avg_risk_score.toFixed(1)} icon={<Gauge className="h-4 w-4" />} sub="0 to 100 indicator" />
          <Kpi label="Active alerts" value={num(k.active_alerts)} icon={<BellRing className="h-4 w-4" />} tone="warn" sub={`${k.high_alerts_open} high severity · ${k.resolution_rate}% resolved`} />
        </>)}
      </div>
      <p className="-mt-3 text-[11px] text-muted">Value at risk is exposure under review (flagged transactions with unresolved alerts). It is not confirmed fraud and not prevented loss. All figures are calculated live from the database.</p>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="AI risk summary" icon={<Sparkles className="h-4 w-4" />} action={d && <SourceBadge source={d.summary.source} />} subtitle={d?.reference_time ? `Latest 24h of data, to ${new Date(d.reference_time + "Z").toUTCString().slice(5, 22)} UTC` : undefined}>
          {d ? <p className="text-sm leading-relaxed">{d.summary.text}</p> : <Skeleton className="h-16" />}
        </Card>
        <Card title="Risk distribution" subtitle="Share of all analysed transactions">
          <div className="flex items-center gap-4">
            <div className="h-40 w-40 shrink-0">
              <ResponsiveContainer><PieChart>
                <Pie data={d?.distribution ?? []} dataKey="count" nameKey="level" innerRadius={44} outerRadius={70} paddingAngle={3} stroke="none">
                  {(d?.distribution ?? []).map((x) => <Cell key={x.level} fill={LEVEL_HEX[x.level]} />)}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} formatter={(v: number, n: string) => [num(v), levelName[n] ?? n]} />
              </PieChart></ResponsiveContainer>
            </div>
            <ul className="flex-1 space-y-2 text-xs">
              {(d?.distribution ?? []).map((x) => (
                <li key={x.level} className="flex items-center justify-between"><span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: LEVEL_HEX[x.level] }} />{levelName[x.level]}</span>
                  <span className="tabular text-muted">{num(x.count)} · {usdCompact(x.value)}</span></li>
              ))}
            </ul>
          </div>
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Risk trend" subtitle="Daily average risk score and number of flagged transactions (last 30 days of data)">
          <div className="h-64">
            <ResponsiveContainer><ComposedChart data={trend} margin={{ left: -12, right: 0, top: 8 }}>
              <defs><linearGradient id="gScore" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={COLORS.brand} stopOpacity={0.45} /><stop offset="100%" stopColor={COLORS.brand} stopOpacity={0} /></linearGradient></defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
              <YAxis yAxisId="l" tickLine={false} axisLine={false} width={40} />
              <YAxis yAxisId="r" orientation="right" tickLine={false} axisLine={false} width={34} />
              <Tooltip contentStyle={tooltipStyle} labelStyle={tooltipLabel} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
              <Bar yAxisId="r" dataKey="flagged" name="Flagged (30+)" fill={COLORS.medium} radius={[3, 3, 0, 0]} maxBarSize={14} opacity={0.85} />
              <Bar yAxisId="r" dataKey="high" name="High (70+)" fill={COLORS.high} radius={[3, 3, 0, 0]} maxBarSize={14} />
              <Area yAxisId="l" type="monotone" dataKey="avg_score" name="Avg risk score" stroke={COLORS.brand} fill="url(#gScore)" strokeWidth={2} />
            </ComposedChart></ResponsiveContainer>
          </div>
        </Card>
        <Card title="Top risk factors" subtitle="Across flagged transactions (business rules)">
          {d?.top_factors.length ? (
            <ul className="space-y-3">
              {d.top_factors.map((f) => (
                <li key={f.key}><div className="mb-1 flex justify-between text-xs"><span className="font-medium">{f.label}</span><span className="tabular text-muted">{f.count} · {f.share_of_flagged}%</span></div>
                  <div className="h-1.5 rounded-full bg-line/60"><div className="h-full rounded-full bg-gradient-to-r from-brand to-cyan" style={{ width: `${Math.min(100, f.share_of_flagged)}%` }} /></div></li>
              ))}
            </ul>
          ) : <Empty title="No flagged transactions yet" hint="Run the simulator to generate some." />}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Transaction volume" subtitle="Daily count and value">
          <div className="h-56">
            <ResponsiveContainer><BarChart data={trend} margin={{ left: -12, right: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
              <YAxis yAxisId="l" tickLine={false} axisLine={false} width={36} />
              <YAxis yAxisId="r" orientation="right" tickLine={false} axisLine={false} width={44} tickFormatter={(v) => usdCompact(v)} />
              <Tooltip contentStyle={tooltipStyle} labelStyle={tooltipLabel} formatter={(v: number, n: string) => (n === "Value" ? usd(v, 0) : num(v))} />
              <Bar yAxisId="l" dataKey="transactions" name="Transactions" fill={COLORS.brand} radius={[3, 3, 0, 0]} maxBarSize={12} opacity={0.9} />
              <Line yAxisId="r" type="monotone" dataKey="value" name="Value" stroke={COLORS.cyan} strokeWidth={2} dot={false} />
            </BarChart></ResponsiveContainer>
          </div>
        </Card>
        <Card className="xl:col-span-2" title="Recent suspicious activity" action={<Link to="/transactions?flagged_only=1" className="text-xs text-brand hover:underline">View all</Link>} pad={false}>
          {d?.recent_suspicious.length ? (
            <ul className="divide-y divide-line/60">
              {d.recent_suspicious.map((t) => (
                <li key={t.id}><button onClick={() => openTxn(t.id)} className="flex w-full items-center gap-3 px-5 py-2.5 text-left transition hover:bg-line/30">
                  <RiskBadge level={t.risk_level} score={t.risk_score} />
                  <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{t.merchant} <span className="text-muted">· {t.customer_name}</span></div>
                    <div className="truncate text-[11px] text-muted">{t.explanation}</div></div>
                  <div className="text-right"><div className="tabular text-sm font-semibold">{usd(t.amount, 0)}</div><div className="text-[11px] text-muted">{relTime(t.timestamp)}</div></div>
                </button></li>
              ))}
            </ul>
          ) : <Empty title="Nothing suspicious" />}
        </Card>
      </div>

      <Card title="Agent activity feed" icon={<Activity className="h-4 w-4" />} subtitle="Most recent multi-agent executions" action={<Link to="/agents" className="text-xs text-brand hover:underline">Agent details</Link>} pad={false}>
        {d?.agent_feed.length ? (
          <ul className="divide-y divide-line/60">
            {d.agent_feed.map((r) => (
              <li key={r.run_id}><button onClick={() => openTxn(r.transaction_id)} className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5 text-left text-sm transition hover:bg-line/30">
                <Cpu className="h-4 w-4 text-cyan" /><span className="font-mono text-xs">{r.transaction_id}</span>
                <RiskBadge level={r.level} score={r.score} /><Badge tone={ACTION_TONE[r.action] ?? "info"}>{ACTION_LABEL[r.action] ?? r.action}</Badge>
                <span className="text-xs text-muted">{usd(r.amount, 0)} · {r.customer_id}</span>
                <span className="ml-auto flex items-center gap-2 text-[11px] text-muted"><Badge>{r.trigger}</Badge><span className="tabular">{r.total_ms.toFixed(1)} ms</span>{relTime(r.started_at)}</span>
              </button></li>
            ))}
          </ul>
        ) : <Empty title="No agent runs yet" />}
      </Card>
    </div>
  );
}
