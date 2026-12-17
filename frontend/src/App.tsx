import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import Overview from "./pages/Overview";

const Transactions = lazy(() => import("./pages/Transactions"));
const RiskIntelligence = lazy(() => import("./pages/RiskIntelligence"));
const Agents = lazy(() => import("./pages/Agents"));
const Simulator = lazy(() => import("./pages/Simulator"));
const ScenarioLab = lazy(() => import("./pages/ScenarioLab"));
const Alerts = lazy(() => import("./pages/Alerts"));
const Copilot = lazy(() => import("./pages/Copilot"));
const Reports = lazy(() => import("./pages/Reports"));
const SettingsPage = lazy(() => import("./pages/Settings"));

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="transactions" element={<Transactions />} />
          <Route path="risk-intelligence" element={<RiskIntelligence />} />
          <Route path="agents" element={<Agents />} />
          <Route path="simulator" element={<Simulator />} />
          <Route path="scenario-lab" element={<ScenarioLab />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="copilot" element={<Copilot />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<div className="py-20 text-center text-muted">Page not found.</div>} />
        </Route>
      </Routes>
    </Suspense>
  );
}
