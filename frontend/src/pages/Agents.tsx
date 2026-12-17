import { useState } from "react";
import { Bot, Cpu, Eye, FileText, Gauge, ShieldCheck, UserCheck } from "lucide-react";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { ACTION_LABEL, ACTION_TONE, dt, title } from "../lib/format";
import type { AgentStep } from "../lib/types";
import { AgentTimeline, Badge, Card, Empty, ErrorBox, PageHeader, RiskBadge, Skeleton, Spinner } from "../components/ui";

interface Info { agents: { name: string; role: string; avg_ms: number; samples: number }[]; total_runs: number; runs_by_trigger: Record<string, number>; llm_runs: number; human_in_the_loop: string }
interface Run { id: number; transaction_id: string; started_at: string; total_ms: number; trigger: string; score: number | null; level: "low" | "medium" | "high" | null; action: string | null; steps: AgentStep[]; llm_used: boolean }
const ICON = [<Eye key="a" className="h-5 w-5" />, <Gauge key="b" className="h-5 w-5" />, <FileText key="c" className="h-5 w-5" />, <ShieldCheck key="d" className="h-5 w-5" />];

export default function Agents() {
  const { dataVersion, openTxn } = useApp();
  const { data: info, error, reload } = useApi<Info>(`/api/agents/info?v=${dataVersion}`, 10000);
  const { data: runs, loading } = useApi<Run[]>(`/api/agents/runs?limit=20&v=${dataVersion}`, 10000);
  const [sel, setSel] = useState<number | null>(null);
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!info) return <Spinner />;
  const run = runs?.find((r) => r.id === sel) ?? runs?.[0];
  return (
    <>
      <PageHeader title="AI Agents" subtitle="Four specialised agents run in sequence for every transaction. Each step is timed, and the whole trace is stored so decisions can be audited." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {info.agents.map((a, i) => (
          <Card key={a.name}>
            <div className="flex items-center gap-3"><span className="rounded-lg bg-brand/15 p-2 text-brand">{ICON[i]}</span><div><div className="text-sm font-semibold">{i + 1}. {a.name}</div><div className="tabular text-[11px] text-muted">avg {a.avg_ms.toFixed(2)} ms over {a.samples} runs</div></div></div>
            <p className="mt-3 text-xs leading-snug text-muted">{a.role}</p>
          </Card>))}
      </div>
      <div className="my-5 grid gap-3 sm:grid-cols-3">
        <Card><div className="flex items-center gap-2 text-xs text-muted"><Cpu className="h-4 w-4" />Total agent runs</div><div className="tabular mt-1 text-2xl font-semibold">{info.total_runs.toLocaleString()}</div><div className="text-[11px] text-muted">{Object.entries(info.runs_by_trigger).map(([k, v]) => `${title(k)}: ${v}`).join(" · ")}</div></Card>
        <Card><div className="flex items-center gap-2 text-xs text-muted"><Bot className="h-4 w-4" />Runs that used an LLM</div><div className="tabular mt-1 text-2xl font-semibold">{info.llm_runs}</div><div className="text-[11px] text-muted">The core pipeline is deterministic and needs no LLM.</div></Card>
        <Card><div className="flex items-center gap-2 text-xs text-muted"><UserCheck className="h-4 w-4" />Human in the loop</div><p className="mt-1 text-[11px] leading-snug">{info.human_in_the_loop}</p></Card>
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <Card title="Recent runs" pad={false}>
          {loading && !runs ? <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div> : !runs?.length ? <Empty title="No agent runs yet" hint="Run a scenario in the Live Simulator." /> : (
            <ul className="max-h-[560px] divide-y divide-line/60 overflow-y-auto">{runs.map((r) => (
              <li key={r.id}><button onClick={() => setSel(r.id)} aria-current={run?.id === r.id} className={`flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-line/30 ${run?.id === r.id ? "bg-brand/10" : ""}`}>
                <div className="min-w-0 flex-1"><div className="font-mono text-xs">{r.transaction_id}</div><div className="text-[11px] text-muted">{dt(r.started_at)} · {r.total_ms.toFixed(1)} ms · {r.trigger}</div></div>
                <RiskBadge level={r.level} score={r.score} /></button></li>))}</ul>)}
        </Card>
        <Card title={run ? `Trace for ${run.transaction_id}` : "Trace"} action={run && <button className="text-xs text-brand hover:underline" onClick={() => openTxn(run.transaction_id)}>Open transaction</button>}
          subtitle={run ? `Run #${run.id} · total ${run.total_ms.toFixed(2)} ms` : undefined}>
          {run ? (<><AgentTimeline steps={run.steps} />{run.action && <div className="mt-4 flex items-center gap-2 text-sm"><span className="text-muted">Final recommendation:</span><Badge tone={ACTION_TONE[run.action]}>{ACTION_LABEL[run.action]}</Badge></div>}</>) : <Empty title="Select a run" />}
        </Card>
      </div>
    </>
  );
}
