export type Level = "low" | "medium" | "high";
export type AlertStatus = "pending" | "investigating" | "resolved";

export interface Factor { key: string; label: string; points: number; evidence: string; share?: number; value?: unknown }
export interface Counterfactual { change: string; new_score: number; new_level: Level; delta: number }
export interface CounterfactualSet { changes: Counterfactual[]; amount_limits: { below_medium: number | null; below_high: number | null } | null }
export interface ActionInfo {
  action: string; label: string; rationale: string; next_steps: string[]; requires_human_approval: boolean;
  alert_required: boolean; severity: Level; note: string;
}
export interface TxnAnalysis {
  features?: Record<string, number | boolean>; evidence?: string[]; limitations?: string[]; counterfactuals?: CounterfactualSet;
  explanation_source?: "local" | "llm"; action?: ActionInfo; ml_points?: number;
}
export interface Txn {
  id: string; customer_id: string; customer_name?: string; amount: number; currency: string; timestamp: string; merchant: string;
  merchant_category: string; location: string; country: string; payment_method: string; beneficiary: string | null;
  transaction_type: string; status: string; is_synthetic_anomaly: boolean | null; anomaly_type: string | null; source: string;
  risk_score: number | null; risk_level: Level | null; rule_points: number | null; ml_score: number | null;
  recommended_action: string | null; analyzed_at: string | null; factors?: Factor[]; explanation?: string | null; analysis?: TxnAnalysis;
}
export interface AgentStep { agent: string; role: string; status: string; duration_ms: number; summary: string; output: Record<string, unknown> }
export interface AgentRunInfo { id: number; total_ms: number; steps: AgentStep[]; llm_used: boolean; trigger: string; started_at: string }
export interface Alert {
  id: number; transaction_id: string; severity: "medium" | "high"; status: AlertStatus; resolution: "approved" | "rejected" | null;
  recommended_action: string; created_at: string; updated_at: string; resolved_at: string | null; resolved_by: string | null;
  transaction?: Txn; notes?: { id: number; author: string; note: string; created_at: string }[];
}
export interface AnalysisResult {
  transaction: Txn; agent_run: AgentRunInfo; alert: Alert | null;
  explanation: { text: string; source: "local" | "llm"; evidence: string[]; limitations: string[]; counterfactuals: CounterfactualSet };
  action: ActionInfo; ml_score: number;
}
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number }
export interface AlertCounts {
  by_status: Record<AlertStatus, number>; open_by_severity: { high: number; medium: number }; total: number; active: number; resolution_rate: number;
}
export interface FactorFreq { key: string; label: string; count: number; avg_points: number; share_of_flagged: number }
export interface TrendDay { date: string; transactions: number; avg_score: number; flagged: number; high: number; value: number; flagged_value: number }
export interface Dashboard {
  reference_time: string | null;
  kpis: {
    total_transactions: number; total_value: number; high: number; medium: number; low: number; high_value: number; flagged_value: number;
    open_exposure: number; avg_risk_score: number; active_alerts: number; high_alerts_open: number; resolution_rate: number;
  };
  alerts: AlertCounts; distribution: { level: Level; count: number; value: number }[]; trend: TrendDay[];
  recent_suspicious: Txn[]; top_factors: FactorFreq[]; summary: { text: string; source: string }; definitions: Record<string, string>;
  agent_feed: { run_id: number; transaction_id: string; started_at: string; total_ms: number; trigger: string; score: number; level: Level; action: string; customer_id: string; amount: number; llm_used: boolean }[];
}
export interface Customer { id: string; name: string; segment: string; home_city: string; home_country: string; transactions: number }
export interface Scenario { id: string; name: string; description: string; icon: string; transactions: number; expected: string }
export interface WhatIfParams {
  customer_id: string; amount: number; transaction_type: string; merchant_category: string; location_mode: "home" | "other_domestic" | "foreign";
  hour: number; beneficiary_mode: "known" | "new" | "none"; recent_10m: number; failed_24h: number;
}
export interface WhatIfResult {
  score: number; level: Level; rule_points: number; ml_points: number; factors: Factor[]; action: ActionInfo; explanation: string;
  counterfactuals: CounterfactualSet; limitations: string[]; profile: { baseline_mean: number; history_size: number };
}
export interface EvalSystem {
  name: string; threshold: string; precision: number; recall: number; f1: number; fpr: number; roc_auc: number; pr_auc: number;
  tp: number; fp: number; tn: number; fn: number; f1_ci95: [number, number]; auc_note: string;
}
export interface Impact {
  metrics: { key: string; label: string; value: number; unit: string; type: "calculated" | "estimate" | "simulated"; definition: string }[];
  disclaimer: string; trend: TrendDay[]; decisions: { rejected: number; approved: number };
}
export interface Intel {
  factors: FactorFreq[]; by_category: { category: string; transactions: number; avg_score: number; flagged: number }[];
  by_hour: { hour: number; transactions: number; avg_score: number; flagged: number }[];
  top_customers: { customer_id: string; name: string; transactions: number; flagged: number; high: number; avg_score: number }[];
  actions: Record<string, number>;
  model: { type: string; ml_weight: number; trained_on: number | null; trained_until: string | null; features: string[]; weights: Record<string, string>; note: string };
  evaluation: null | { config: Record<string, any>; systems: EvalSystem[]; hybrid_recall_by_anomaly_type_test: Record<string, { count: number; recall_at_30: number; recall_at_70: number }>; limitations: string[] };
}
export interface AuditItem { id: number; timestamp: string; actor: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown> | null }
