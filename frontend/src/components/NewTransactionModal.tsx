import { useState } from "react";
import { Send } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import type { AnalysisResult, Customer } from "../lib/types";
import { ACTION_LABEL } from "../lib/format";
import { Button, Field, Modal, RiskBadge, inputCls } from "./ui";

const CATS = ["groceries", "restaurants", "shopping", "electronics", "jewelry", "transport", "utilities", "travel", "entertainment", "healthcare", "crypto_exchange", "gambling", "gift_cards", "money_transfer", "transfer", "cash_withdrawal", "other"];

export function NewTransactionModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: customers } = useApi<Customer[]>(open ? "/api/customers?limit=200" : null);
  const { bump, openTxn } = useApp();
  const { toast } = useToast();
  const [f, setF] = useState({ customer_id: "", amount: "250", transaction_type: "purchase", merchant: "Test Merchant", merchant_category: "shopping", location: "", country: "", beneficiary: "" });
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AnalysisResult | null>(null);
  const set = (k: string, v: string) => setF((p) => ({ ...p, [k]: v }));
  const cust = customers?.find((c) => c.id === f.customer_id);
  const pickCustomer = (id: string) => { const c = customers?.find((x) => x.id === id); setF((p) => ({ ...p, customer_id: id, location: c?.home_city ?? "", country: c?.home_country ?? "" })); };
  const submit = async () => {
    setBusy(true);
    try {
      const body: Record<string, unknown> = { ...f, amount: Number(f.amount) };
      if (!f.beneficiary || f.transaction_type !== "transfer") delete body.beneficiary;
      const r = await api.post<AnalysisResult>("/api/transactions", body);
      setRes(r); bump(); toast("success", `Analysed ${r.transaction.id}: ${r.transaction.risk_level} risk`);
    } catch (e) { toast("error", (e as Error).message); } finally { setBusy(false); }
  };
  const close = () => { setRes(null); onClose(); };
  return (
    <Modal open={open} onClose={close} wide title="Submit a transaction for analysis"
      footer={res ? <><Button variant="ghost" onClick={() => setRes(null)}>Submit another</Button><Button onClick={() => { const id = res.transaction.id; close(); openTxn(id); }}>View full analysis</Button></>
        : <><Button variant="ghost" onClick={close}>Cancel</Button><Button icon={<Send className="h-4 w-4" />} loading={busy} disabled={!f.customer_id || !f.amount} onClick={submit}>Run agents</Button></>}>
      {res ? (
        <div className="space-y-3 text-sm">
          <div className="flex items-center gap-3"><RiskBadge level={res.transaction.risk_level} score={res.transaction.risk_score} /><span className="font-mono text-xs">{res.transaction.id}</span></div>
          <p>{res.transaction.explanation}</p>
          <p className="text-xs text-muted">Recommended: <b className="text-fg">{ACTION_LABEL[res.action.action]}</b> · agents finished in {res.agent_run.total_ms.toFixed(1)} ms{res.alert && ` · alert #${res.alert.id} created`}</p>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2"><Field label="Customer"><select className={inputCls} value={f.customer_id} onChange={(e) => pickCustomer(e.target.value)} aria-label="Customer">
            <option value="">Select a synthetic customer...</option>{customers?.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.name} ({c.home_city})</option>)}</select></Field></div>
          <Field label="Amount (USD)"><input className={inputCls} type="number" min="0.01" step="0.01" value={f.amount} onChange={(e) => set("amount", e.target.value)} /></Field>
          <Field label="Type"><select className={inputCls} value={f.transaction_type} onChange={(e) => set("transaction_type", e.target.value)}>{["purchase", "transfer", "bill_payment", "withdrawal", "salary"].map((t) => <option key={t}>{t}</option>)}</select></Field>
          <Field label="Merchant"><input className={inputCls} value={f.merchant} maxLength={120} onChange={(e) => set("merchant", e.target.value)} /></Field>
          <Field label="Category"><select className={inputCls} value={f.merchant_category} onChange={(e) => set("merchant_category", e.target.value)}>{CATS.map((t) => <option key={t}>{t}</option>)}</select></Field>
          <Field label="City"><input className={inputCls} value={f.location} onChange={(e) => set("location", e.target.value)} placeholder={cust?.home_city} /></Field>
          <Field label="Country"><input className={inputCls} value={f.country} onChange={(e) => set("country", e.target.value)} placeholder={cust?.home_country} /></Field>
          {f.transaction_type === "transfer" && <div className="col-span-2"><Field label="Beneficiary ID" hint="Use an unfamiliar ID such as BEN-9999 to simulate a new beneficiary."><input className={inputCls} value={f.beneficiary} onChange={(e) => set("beneficiary", e.target.value)} placeholder="BEN-9999" /></Field></div>}
        </div>
      )}
    </Modal>
  );
}
