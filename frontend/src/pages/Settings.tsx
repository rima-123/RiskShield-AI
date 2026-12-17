import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ExternalLink, Moon, RefreshCw, Sun } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { Badge, Button, Card, ErrorBox, Field, Modal, PageHeader, Spinner, inputCls } from "../components/ui";

interface S {
  version: string; llm: { provider: string; label: string; configured: boolean }; thresholds: { low_max: number; medium_min: number; high_min: number };
  ml_weight: number; weights: Record<string, unknown>; cors_origins: string[]; demo_seed: number; model: { trained_on: number | null; trained_until: string | null }; disclaimer: string;
}
interface Demo { customers: number; transactions: number; alerts: number; agent_runs: number; labelled_synthetic: number; seed: number }

export default function Settings() {
  const { data: s, error, reload } = useApi<S>("/api/settings");
  const { data: d, reload: reloadDemo } = useApi<Demo>("/api/demo/status");
  const { theme, toggleTheme, analyst, setAnalyst, autoRefresh, setAutoRefresh, bump } = useApp();
  const { toast } = useToast();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const reset = async () => {
    setBusy(true);
    try { await api.post("/api/demo/reset", {}); toast("success", "Demo data reset and re-seeded."); setConfirm(false); bump(); reloadDemo(); reload(); }
    catch (e) { toast("error", (e as Error).message); } finally { setBusy(false); }
  };
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!s) return <Spinner />;
  return (
    <>
      <PageHeader title="Settings" subtitle="Preferences are stored in this browser. System values are read from the running backend." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Preferences">
          <div className="space-y-4">
            <Field label="Analyst name" hint="Recorded in the audit log for your decisions and notes."><input className={inputCls} maxLength={40} value={analyst} onChange={(e) => setAnalyst(e.target.value)} aria-label="Analyst name" /></Field>
            <div className="flex items-center justify-between"><span className="text-sm">Theme</span><Button variant="outline" onClick={toggleTheme} icon={theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}>Switch to {theme === "dark" ? "light" : "dark"}</Button></div>
            <label className="flex items-center justify-between text-sm"><span>Auto-refresh dashboards</span><input type="checkbox" className="h-4 w-4 accent-brand" checked={autoRefresh} onChange={(e) => setAutoRefresh(e.target.checked)} aria-label="Auto refresh" /></label>
          </div>
        </Card>
        <Card title="AI / LLM integration" subtitle="Optional. The product works fully without any API key.">
          <div className="flex items-center gap-2 text-sm"><Badge tone={s.llm.configured ? "info" : "neutral"}>{s.llm.label}</Badge>{!s.llm.configured && <span className="text-xs text-muted">Set GEMINI_API_KEY or OPENAI_API_KEY in the backend environment to enable LLM-written wording.</span>}</div>
          <p className="mt-3 text-xs text-muted">LLM text is always labelled. Scores, factors and actions never depend on an LLM.</p>
          <a href="/docs" target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-1.5 text-sm text-brand hover:underline">Open API docs (Swagger) <ExternalLink className="h-3.5 w-3.5" /></a>
        </Card>
        <Card title="Risk engine configuration (read-only)">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">Low</dt><dd>0 to {s.thresholds.low_max}</dd><dt className="text-muted">Medium</dt><dd>{s.thresholds.medium_min} to {s.thresholds.high_min - 1}</dd><dt className="text-muted">High</dt><dd>{s.thresholds.high_min} to 100</dd>
            <dt className="text-muted">ML weight</dt><dd>{s.ml_weight}</dd><dt className="text-muted">Model trained on</dt><dd>{s.model.trained_on?.toLocaleString() ?? "n/a"} transactions</dd><dt className="text-muted">Version</dt><dd>{s.version}</dd>
          </dl>
          <p className="mt-3 text-[11px] text-muted">Scores are risk indicators, not fraud probabilities. See docs/SCORING.md for the full weight table.</p>
        </Card>
        <Card title="Demo data" subtitle="All data is synthetic and reproducible (fixed seed).">
          {d && <dl className="grid grid-cols-2 gap-y-2 text-sm"><dt className="text-muted">Customers</dt><dd>{d.customers}</dd><dt className="text-muted">Transactions</dt><dd>{d.transactions.toLocaleString()}</dd><dt className="text-muted">Alerts</dt><dd>{d.alerts}</dd><dt className="text-muted">Agent runs</dt><dd>{d.agent_runs}</dd><dt className="text-muted">Seed</dt><dd>{d.seed}</dd></dl>}
          <div className="mt-4 flex flex-wrap gap-2"><Button variant="danger" icon={<RefreshCw className="h-4 w-4" />} onClick={() => setConfirm(true)}>Reset demo data</Button><Link to="/transactions"><Button variant="outline">Upload CSV</Button></Link></div>
        </Card>
        <Card className="lg:col-span-2" title="Disclaimer"><p className="flex gap-2 text-sm text-muted"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" />{s.disclaimer}</p></Card>
      </div>
      <Modal open={confirm} onClose={() => setConfirm(false)} title="Reset demo data?" footer={<><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button><Button variant="danger" loading={busy} onClick={reset}>Reset everything</Button></>}>
        <p className="text-sm">This deletes all transactions, alerts, notes, agent runs and audit entries (including anything you uploaded or simulated), then regenerates the seeded synthetic dataset and retrains the model. It takes a couple of seconds.</p>
      </Modal>
    </>
  );
}
