import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { BarChart3, History as HistoryIcon, LayoutDashboard, Menu, Plus, Settings as SettingsIcon, Sparkles, Target, Users } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { fmtDate, hostOf } from "../lib/format";
import ApiStatus from "./ApiStatus";
import Brand from "./Brand";
import Dialog from "./Dialog";
import UrlForm from "./UrlForm";

const NAV = [
  { to: "/overview", label: "Overview", icon: LayoutDashboard },
  { to: "/report", label: "GEO Analysis", icon: BarChart3 },
  { to: "/citation", label: "Citation Prediction", icon: Target },
  { to: "/competitors", label: "Competitor Analysis", icon: Users },
  { to: "/recommendations", label: "AI Recommendations", icon: Sparkles },
  { to: "/history", label: "Analysis History", icon: HistoryIcon },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];

export default function AppLayout() {
  const { current } = useAnalysis();
  const [navOpen, setNavOpen] = useState(false);
  const [dialog, setDialog] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setNavOpen(false), [pathname]);
  const d = current?.data;

  return (
    <div className="app">
      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Application navigation">
        <div className="sidebar-top"><Brand to="/" sub /></div>
        <nav className="side-nav">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className="side-link">
              <Icon size={18} aria-hidden="true" /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <ApiStatus />
          <NavLink to="/" className="side-home">Back to home page</NavLink>
        </div>
      </aside>
      {navOpen && <div className="scrim" onClick={() => setNavOpen(false)} />}

      <div className="app-main">
        <header className="topbar">
          <button className="icon-btn menu-btn" aria-label="Open navigation" aria-expanded={navOpen} onClick={() => setNavOpen(true)}><Menu size={20} /></button>
          <div className="context">
            {d ? (
              <>
                <span className="context-site"><i aria-hidden="true" />{hostOf(d.url)}</span>
                <span className="context-meta">Topic: {d.target_query || "—"}</span>
                <span className="context-meta hide-sm">Analyzed {fmtDate(current.analyzedAt)}</span>
              </>
            ) : <span className="context-meta">No website analyzed yet</span>}
          </div>
          <button className="btn btn-sm" onClick={() => setDialog(true)}><Plus size={16} /> New analysis</button>
        </header>
        <main className="page" key={pathname}><Outlet /></main>
      </div>

      <Dialog open={dialog} onClose={() => setDialog(false)} title="Analyze a website">
        <UrlForm variant="inline" autoFocus onDone={() => setDialog(false)} />
      </Dialog>
    </div>
  );
}
