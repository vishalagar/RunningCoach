import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import {
  fetchActiveGoal,
  fetchActivePlan,
  fetchMe,
  fetchNotes,
  fetchPredictions,
  logout,
  rebuildActiveGoal,
} from "./api.js";
import { Logo, Toast } from "./components/ui.jsx";
import Login from "./pages/Login.jsx";
import Setup from "./pages/Setup.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import PlanPage from "./pages/PlanPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import CoachPage from "./pages/CoachPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import GroupsPage from "./pages/GroupsPage.jsx";
import AdminPage from "./pages/AdminPage.jsx";

const NAV = [
  { path: "/", label: "Today" },
  { path: "/plan", label: "Plan" },
  { path: "/history", label: "History" },
  { path: "/coach", label: "Coach" },
  { path: "/groups", label: "Groups" },
  { path: "/settings", label: "Settings" },
];

const STANDALONE_ROUTES = new Set(["/admin", "/groups", "/settings"]);

function useHashRoute() {
  const [route, setRoute] = useState(
    () => window.location.hash.slice(1) || "/",
  );
  useEffect(() => {
    const onChange = () => setRoute(window.location.hash.slice(1) || "/");
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

function TopBar({ user, route }) {
  return (
    <header className="topbar">
      <a href="#/" className="brand-link">
        <Logo />
      </a>
      <nav className="main-nav" aria-label="Main">
        {NAV.map((item) => (
          <a
            key={item.path}
            href={`#${item.path}`}
            className={route === item.path ? "nav-link active" : "nav-link"}
          >
            {item.label}
          </a>
        ))}
      </nav>
      <span className="runner">Runner / {user.name.split(" ")[0]}</span>
    </header>
  );
}

function App() {
  const route = useHashRoute();
  const [user, setUser] = useState(null);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [needsGoal, setNeedsGoal] = useState(false);
  const [planNeedsRecovery, setPlanNeedsRecovery] = useState(false);
  const [rebuildingPlan, setRebuildingPlan] = useState(false);
  const [toast, setToast] = useState(null);
  const [loadError, setLoadError] = useState("");

  const reload = useCallback(async () => {
    try {
      const [goal, plan, predictions, notes] = await Promise.all([
        fetchActiveGoal(),
        fetchActivePlan(),
        fetchPredictions(),
        fetchNotes(),
      ]);
      setData({
        goal,
        plan,
        predictions,
        prediction: predictions.at(-1),
        notes,
      });
      setNeedsGoal(false);
      setPlanNeedsRecovery(false);
      setLoadError("");
    } catch (error) {
      if (error.message.includes("Create a race")) {
        setNeedsGoal(true);
        setPlanNeedsRecovery(false);
      } else if (error.message.includes("coach has not built a plan")) {
        setNeedsGoal(false);
        setPlanNeedsRecovery(true);
        setLoadError("");
      } else {
        setLoadError(error.message);
      }
    }
  }, []);

  useEffect(() => {
    fetchMe()
      .then(async (me) => {
        setUser(me);
        await reload();
      })
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, [reload]);

  const onLogin = async (me) => {
    setUser(me);
    setPlanNeedsRecovery(false);
    await reload();
  };

  const onLogout = async () => {
    await logout();
    setUser(null);
    setData(null);
    setNeedsGoal(false);
    setPlanNeedsRecovery(false);
    setLoadError("");
    window.location.hash = "/";
  };

  const rebuildPlan = async () => {
    setRebuildingPlan(true);
    setLoadError("");
    try {
      await rebuildActiveGoal();
      await reload();
    } catch (error) {
      setLoadError(error.message);
    } finally {
      setRebuildingPlan(false);
    }
  };

  if (loading)
    return (
      <div className="loading">
        <Logo />
        <span>Finding your stride…</span>
      </div>
    );
  if (!user) return <Login onLogin={onLogin} />;
  // A runner can join a crew, adjust their account, or (if allowlisted) unlock
  // administration before creating a personal race. These routes therefore
  // bypass the goal/plan gate without bypassing normal authentication.
  const canShowWithoutPlan = STANDALONE_ROUTES.has(route);
  if (needsGoal && !canShowWithoutPlan) return <Setup onCreated={reload} />;
  if (planNeedsRecovery && !canShowWithoutPlan)
    return (
      <div className="loading recovery-state">
        <Logo />
        <p className="eyebrow">Your race is saved</p>
        <h1>Your plan needs one more pass.</h1>
        <p>
          The coach did not finish building your plan. Rebuild it from your
          saved goal and run history.
        </p>
        {loadError && <p className="error">{loadError}</p>}
        <button className="primary" onClick={rebuildPlan} disabled={rebuildingPlan}>
          {rebuildingPlan ? "Rebuilding your plan…" : "Rebuild my plan"}
          <span>→</span>
        </button>
      </div>
    );
  if (loadError && !canShowWithoutPlan)
    return (
      <div className="loading">
        <Logo />
        <span>{loadError}</span>
        <button className="choice" onClick={reload}>
          Retry
        </button>
      </div>
    );
  if (!data && !canShowWithoutPlan)
    return (
      <div className="loading">
        <Logo />
        <span>Loading your training…</span>
      </div>
    );

  const page = {
    "/": <Dashboard data={data} reload={reload} setToast={setToast} />,
    "/plan": <PlanPage data={data} />,
    "/history": <HistoryPage reload={reload} setToast={setToast} />,
    "/coach": <CoachPage reload={reload} />,
    "/groups": <GroupsPage setToast={setToast} />,
    "/settings": (
      <SettingsPage
        user={user}
        onUserUpdated={setUser}
        onLogout={onLogout}
        setToast={setToast}
      />
    ),
    // Deliberately omitted from NAV: API guards, not obscurity, protect it.
    "/admin": <AdminPage />,
  }[route] || <Dashboard data={data} reload={reload} setToast={setToast} />;

  return (
    <main className="app-shell">
      <TopBar user={user} route={route} />
      {page}
      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
