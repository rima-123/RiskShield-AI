import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Activity, ArrowLeftRight, BellRing, Bot, BrainCircuit, FileText, FlaskConical, LayoutDashboard, Menu, Moon, Settings, ShieldCheck, Sparkles, Sun, UserRound, X } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { useApp } from "../context/AppContext";
import { useApi } from "../lib/hooks";
import type { Paged, Alert, AlertCounts } from "../lib/types";
import { TransactionDrawer } from "./TransactionDrawer";
import { cx } from "./ui";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/transactions", label: "Transactions", icon: ArrowLeftRight },
  { to: "/risk-intelligence", label: "Risk Intelligence", icon: BrainCircuit },
  { to: "/agents", label: "AI Agents", icon: Bot },
  { to: "/simulator", label: "Live Simulator", icon: Activity },
  { to: "/scenario-lab", label: "Risk Scenario Lab", icon: FlaskConical },
  { to: "/alerts", label: "Alerts & Cases", icon: BellRing, badge: true },
  { to: "/copilot", label: "AI Copilot", icon: Sparkles },
  { to: "/reports", label: "Reports", icon: FileText },
  { to: "/settings", label: "Settings", icon: Settings },
];

function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan to-brand-600 shadow-lg shadow-brand/30"><ShieldCheck className="h-5 w-5 text-white" /></div>
      <div className="leading-tight"><div className="text-[15px] font-semibold tracking-tight">RiskShield <span className="text-cyan">AI</span></div><div className="text-[10px] uppercase tracking-[0.18em] text-muted">Detect. Explain. Prevent.</div></div>
    </div>
  );
}

function SideNav({ onNavigate }: { onNavigate?: () => void }) {
  const { data } = useApi<Paged<Alert> & { counts: AlertCounts }>("/api/alerts?status=open&page_size=1", 15000);
  const high = data?.counts.open_by_severity.high ?? 0;
  return (
    <nav aria-label="Main navigation" className="mt-6 flex flex-1 flex-col gap-0.5">
      {NAV.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.end} onClick={onNavigate}
          className={({ isActive }) => cx("group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
            isActive ? "bg-brand/15 text-blue-400 shadow-glow" : "text-muted hover:bg-line/50 hover:text-fg")}>
          <n.icon className="h-[18px] w-[18px]" />
          <span className="flex-1">{n.label}</span>
          {n.badge && high > 0 && <span className="tabular rounded-full bg-bad px-1.5 py-0.5 text-[10px] font-semibold text-white" title={`${high} open high-severity alerts`}>{high}</span>}
        </NavLink>
      ))}
    </nav>
  );
}

export function Layout() {
  const { theme, toggleTheme, analyst } = useApp();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-line bg-panel/70 p-4 backdrop-blur lg:flex">
        <Brand />
        <SideNav />
        <div className="rounded-xl border border-line bg-bg/60 p-3 text-[11px] leading-relaxed text-muted">
          Prototype running on <b className="text-fg">synthetic data</b>. Actions are recommendations; a human decides.
        </div>
      </aside>

      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
            <motion.aside initial={{ x: -280 }} animate={{ x: 0 }} exit={{ x: -280 }} className="absolute inset-y-0 left-0 flex w-64 flex-col bg-panel p-4">
              <div className="flex items-center justify-between"><Brand /><button aria-label="Close menu" onClick={() => setOpen(false)}><X className="h-5 w-5" /></button></div>
              <SideNav onNavigate={() => setOpen(false)} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="border-b border-warn/30 bg-warn/10 px-4 py-1.5 text-center text-[11px] text-amber-500" role="note">
          Financial risk management prototype using <b>synthetic demonstration data</b>. Not a production-certified banking system. Risk scores are indicators, not calibrated fraud probabilities.
        </div>
        <header className="flex items-center justify-between gap-3 border-b border-line bg-panel/60 px-4 py-2.5 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button aria-label="Open menu" className="rounded-lg p-1.5 text-muted hover:bg-line/50 lg:hidden" onClick={() => setOpen(true)}><Menu className="h-5 w-5" /></button>
            <div className="text-sm font-medium text-muted">{NAV.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)))?.label ?? "RiskShield AI"}</div>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full border border-ok/30 bg-ok/10 px-2.5 py-1 text-[11px] font-medium text-emerald-500 sm:inline-flex"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ok" />Live monitoring</span>
            <span className="hidden items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-[11px] text-muted sm:inline-flex"><UserRound className="h-3 w-3" />{analyst}</span>
            <button onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`} className="rounded-lg border border-line p-2 text-muted transition hover:text-fg">
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto"><div className="mx-auto max-w-[1500px] p-4 sm:p-6"><Outlet /></div></main>
      </div>
      <TransactionDrawer />
    </div>
  );
}
