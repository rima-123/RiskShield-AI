import { Fragment, useEffect, useRef, useState } from "react";
import { Bot, Send, Sparkles, User } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { Badge, Button, Card, PageHeader, SourceBadge, inputCls } from "../components/ui";

interface Msg { role: "user" | "assistant"; text: string; source?: string; intent?: string }
interface Settings { llm: { configured: boolean; label: string } }
const SUGGEST = [
  "Give me a summary of current risk", "What are the riskiest transactions?", "How much value is at risk right now?",
  "What are the top risk factors?", "What preventive actions do you recommend?", "How many alerts are open?",
];
const ID_RE = /(TXN-\d{4,}|SIM-[A-Za-z0-9-]+|CUST-\d{3,})/g;

function Linkified({ text }: { text: string }) {
  const { openTxn } = useApp();
  const parts = text.split(ID_RE);
  return (
    <>
      {parts.map((p, i) => /^(TXN|SIM)-/.test(p) ? (
        <button key={i} onClick={() => openTxn(p)} className="font-mono text-brand underline decoration-dotted hover:text-cyan">{p}</button>
      ) : <Fragment key={i}>{p}</Fragment>)}
    </>
  );
}

export default function Copilot() {
  const { data: st } = useApi<Settings>("/api/settings");
  const { txnId } = useApp();
  const [msgs, setMsgs] = useState<Msg[]>([{ role: "assistant", source: "local", text: "Hi, I'm the RiskShield Copilot. Ask me about current risk, a specific transaction (for example \"Explain TXN-000123\"), a customer, open alerts, value at risk or preventive actions. My answers are computed from the live database." }]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const ask = async (question: string) => {
    const text = question.trim();
    if (!text || busy) return;
    setMsgs((m) => [...m, { role: "user", text }]);
    setQ(""); setBusy(true);
    try {
      const r = await api.post<{ answer: string; intent: string; source?: string }>("/api/copilot", { question: text, transaction_id: txnId });
      setMsgs((m) => [...m, { role: "assistant", text: r.answer, source: r.source ?? "local", intent: r.intent }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", text: `Sorry, that failed: ${(e as Error).message}`, source: "local" }]);
    } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="AI Copilot" subtitle="Ask questions in plain English. Answers come from a deterministic local engine over the live data; an optional LLM can rephrase them when an API key is configured."
        actions={<Badge tone={st?.llm.configured ? "info" : "neutral"}>{st ? (st.llm.configured ? `LLM: ${st.llm.label}` : "Local engine (no LLM key)") : "..."}</Badge>} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <Card pad={false} className="flex h-[calc(100vh-15rem)] min-h-[420px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
            {msgs.map((m, i) => (
              <div key={i} className={m.role === "user" ? "flex flex-row-reverse gap-3" : "flex gap-3"}>
                <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${m.role === "user" ? "bg-line" : "bg-brand text-white"}`}>{m.role === "user" ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</div>
                <div className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${m.role === "user" ? "bg-brand/15" : "bg-line/50"}`}>
                  <div className="whitespace-pre-wrap"><Linkified text={m.text} /></div>
                  {m.role === "assistant" && m.source && i > 0 && <div className="mt-2"><SourceBadge source={m.source} /></div>}
                </div>
              </div>
            ))}
            {busy && <div className="flex gap-3"><div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand text-white"><Bot className="h-4 w-4" /></div><div className="rounded-2xl bg-line/50 px-4 py-3 text-sm text-muted">Thinking...</div></div>}
            <div ref={end} />
          </div>
          <form className="flex gap-2 border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
            <input aria-label="Ask the copilot" className={inputCls} maxLength={500} placeholder="Ask about risk, a transaction, a customer..." value={q} onChange={(e) => setQ(e.target.value)} />
            <Button type="submit" icon={<Send className="h-4 w-4" />} disabled={!q.trim() || busy}>Send</Button>
          </form>
        </Card>
        <Card title="Try asking" icon={<Sparkles className="h-4 w-4" />}>
          <div className="flex flex-col gap-2">
            {SUGGEST.map((s) => <button key={s} onClick={() => ask(s)} disabled={busy} className="rounded-lg border border-line px-3 py-2 text-left text-xs transition hover:border-brand hover:bg-brand/10 disabled:opacity-50">{s}</button>)}
          </div>
          <p className="mt-4 text-[11px] leading-snug text-muted">Tip: open a transaction first, then ask "explain this transaction". Click any transaction ID in an answer to open its full analysis.</p>
        </Card>
      </div>
    </>
  );
}
