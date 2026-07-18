import { useCallback, useEffect, useState } from "react";
import {
  fetchAdminOverview,
  fetchAdminStatus,
  fetchAdminUser,
  lockAdmin,
  unlockAdmin,
} from "../api.js";
import { formatDate, paceLabel, secondsToClock } from "../format.js";
import { Thinking } from "../components/ui.jsx";

function Metric({ value, label, detail }) {
  return (
    <article className="admin-metric">
      <strong>{value}</strong>
      <span>{label}</span>
      {detail && <small>{detail}</small>}
    </article>
  );
}

function RunnerRow({ runner, selected, onSelect }) {
  const goal = runner.active_goal;
  return (
    <button
      type="button"
      className={selected ? "admin-runner-row selected" : "admin-runner-row"}
      onClick={() => onSelect(runner.id)}
    >
      <span className="admin-runner-name">
        <b>{runner.name}</b>
        <small>{runner.email}</small>
      </span>
      <span>{runner.runs_last_7_days} runs</span>
      <span>{runner.distance_last_30_days.toFixed(1)} km / 30d</span>
      <span className="admin-goal-cell">
        {goal ? `${goal.race_name} · ${goal.days_remaining}d` : "No active goal"}
      </span>
      <span className="admin-prediction-cell">
        {runner.latest_prediction_seconds
          ? `${secondsToClock(runner.latest_prediction_seconds)} · ${runner.latest_prediction_confidence}`
          : "No prediction"}
      </span>
      <span aria-hidden="true">→</span>
    </button>
  );
}

function RunnerDetail({ detail, loading }) {
  if (loading) return <Thinking label="Loading runner record…" />;
  if (!detail) {
    return <p className="form-hint">Choose a runner to inspect their training record.</p>;
  }
  const { user, groups, goals, runs, predictions, plans } = detail;
  return (
    <div className="admin-detail-content">
      <div className="admin-detail-title">
        <div>
          <p className="eyebrow">Runner record</p>
          <h2>{user.name}</h2>
          <p>{user.email} · {user.city} · {user.timezone}</p>
        </div>
        <span className="admin-personality">{user.coach_personality} coach</span>
      </div>

      <section className="admin-detail-section">
        <h3>Groups</h3>
        {groups.length ? (
          <div className="admin-chip-row">
            {groups.map((group) => <span className="admin-chip" key={group.id}>{group.name} · {group.role}</span>)}
          </div>
        ) : <p className="form-hint">Not in a group yet.</p>}
      </section>

      <section className="admin-detail-section">
        <h3>Goals</h3>
        {goals.length ? (
          <ul className="admin-compact-list">
            {goals.map((goal) => (
              <li key={goal.id}>
                <b>{goal.race_name}</b>
                <span>{goal.distance_km} km · {formatDate(goal.race_date)} · {goal.status}</span>
              </li>
            ))}
          </ul>
        ) : <p className="form-hint">No race goals saved.</p>}
      </section>

      <div className="admin-detail-split">
        <section className="admin-detail-section">
          <h3>Latest runs</h3>
          {runs.length ? (
            <ul className="admin-compact-list">
              {runs.slice(0, 8).map((run) => (
                <li key={run.id}>
                  <b>{run.distance_km} km · {formatDate(run.date)}</b>
                  <span>{secondsToClock(run.duration_seconds)} · {paceLabel(run.avg_pace_sec_per_km)} · {run.source}</span>
                </li>
              ))}
            </ul>
          ) : <p className="form-hint">No runs logged.</p>}
        </section>
        <section className="admin-detail-section">
          <h3>Coach signal</h3>
          {predictions[0] ? (
            <>
              <p className="admin-detail-prediction">{secondsToClock(predictions[0].predicted_time_seconds)}</p>
              <p className="form-hint">{predictions[0].confidence} confidence · {predictions[0].top_factor}</p>
            </>
          ) : <p className="form-hint">No prediction yet.</p>}
          <p className="admin-plan-count">{plans.length} recent plan version{plans.length === 1 ? "" : "s"}</p>
        </section>
      </div>
    </div>
  );
}

export default function AdminPage() {
  const [status, setStatus] = useState(null);
  const [overview, setOverview] = useState(null);
  const [detail, setDetail] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [credentials, setCredentials] = useState({ password: "", accessKey: "" });
  const [loadingOverview, setLoadingOverview] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [unlocking, setUnlocking] = useState(false);
  const [error, setError] = useState("");

  const refreshStatus = useCallback(async () => {
    try {
      const next = await fetchAdminStatus();
      setStatus(next);
      if (!next.unlocked) {
        setOverview(null);
        setDetail(null);
        setSelectedId(null);
      }
      setError("");
      return next;
    } catch (err) {
      setError(err.message);
      return null;
    }
  }, []);

  const loadOverview = useCallback(async () => {
    setLoadingOverview(true);
    try {
      setOverview(await fetchAdminOverview());
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingOverview(false);
    }
  }, []);

  useEffect(() => {
    refreshStatus();
  }, [refreshStatus]);

  useEffect(() => {
    if (status?.unlocked) loadOverview();
  }, [status?.unlocked, loadOverview]);

  const submitUnlock = async (event) => {
    event.preventDefault();
    setUnlocking(true);
    setError("");
    try {
      await unlockAdmin(credentials.password, credentials.accessKey);
      setCredentials({ password: "", accessKey: "" });
      const next = await refreshStatus();
      if (next?.unlocked) await loadOverview();
    } catch (err) {
      setError(err.message);
    } finally {
      setUnlocking(false);
    }
  };

  const selectRunner = async (userId) => {
    setSelectedId(userId);
    setDetail(null);
    setLoadingDetail(true);
    try {
      setDetail(await fetchAdminUser(userId));
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingDetail(false);
    }
  };

  const relock = async () => {
    try {
      await lockAdmin();
      await refreshStatus();
    } catch (err) {
      setError(err.message);
    }
  };

  if (!status && !error) return <Thinking label="Checking admin access…" />;

  if (!status?.configured) {
    return (
      <section className="admin-gate card">
        <p className="eyebrow">Private operations route</p>
        <h1>Admin access is not configured.</h1>
        <p className="lede">Set the admin email allowlist, password, and separate access key in the server environment before using this view.</p>
        {error && <p className="error">{error}</p>}
      </section>
    );
  }

  if (!status.allowed) {
    return (
      <section className="admin-gate card">
        <p className="eyebrow">Private operations route</p>
        <h1>This runner is not on the admin allowlist.</h1>
        <p className="lede">Sign in with an allowed account, then use the password and access key to unlock monitoring.</p>
        {error && <p className="error">{error}</p>}
      </section>
    );
  }

  if (!status.unlocked) {
    return (
      <section className="admin-gate card">
        <p className="eyebrow">Private operations route</p>
        <h1>Unlock the control room.</h1>
        <p className="lede">This session needs both the admin password and the separate server access key. It locks again after {status.session_ttl_hours} hours.</p>
        <form className="admin-unlock-form" onSubmit={submitUnlock}>
          <label>
            Admin password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={credentials.password}
              onChange={(event) => setCredentials({ ...credentials, password: event.target.value })}
            />
          </label>
          <label>
            Access key
            <input
              type="password"
              autoComplete="off"
              required
              value={credentials.accessKey}
              onChange={(event) => setCredentials({ ...credentials, accessKey: event.target.value })}
            />
          </label>
          {error && <p className="error">{error}</p>}
          <button className="primary" disabled={unlocking}>
            {unlocking ? "Unlocking…" : "Unlock admin view"}<span>→</span>
          </button>
        </form>
      </section>
    );
  }

  const totals = overview?.totals;
  return (
    <>
      <section className="page-heading admin-heading">
        <div>
          <p className="eyebrow">Admin / operational monitoring</p>
          <h1>The club control room.</h1>
          <p className="lede">Training activity across runners and groups. Conversations and uploaded images stay out of this view.</p>
        </div>
        <button type="button" className="admin-lock" onClick={relock}>Lock admin view</button>
      </section>

      {error && <p className="error">{error}</p>}
      {loadingOverview && !overview && <Thinking label="Loading club activity…" />}
      {totals && (
        <section className="admin-metrics" aria-label="Club totals">
          <Metric value={totals.users} label="runners" />
          <Metric value={totals.groups} label="groups" />
          <Metric value={totals.active_users_7_days} label="active this week" />
          <Metric value={`${totals.distance_last_7_days.toFixed(1)} km`} label="team volume" detail={`${totals.runs_last_7_days} runs in 7 days`} />
        </section>
      )}

      {overview && (
        <section className="admin-board card">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Runner pulse</p>
              <h2>Who is moving, and toward what.</h2>
            </div>
            <button type="button" className="quiet-action admin-refresh" onClick={loadOverview} disabled={loadingOverview}>
              {loadingOverview ? "Refreshing…" : "Refresh activity"}<span>↻</span>
            </button>
          </div>
          <div className="admin-runner-list">
            <div className="admin-runner-labels" aria-hidden="true">
              <span>Runner</span><span>7 days</span><span>Training volume</span><span>Race focus</span><span>Prediction</span><span />
            </div>
            {overview.users.map((runner) => (
              <RunnerRow key={runner.id} runner={runner} selected={runner.id === selectedId} onSelect={selectRunner} />
            ))}
          </div>
        </section>
      )}

      {overview && (
        <section className="admin-detail card">
          <RunnerDetail detail={detail} loading={loadingDetail} />
        </section>
      )}
    </>
  );
}
