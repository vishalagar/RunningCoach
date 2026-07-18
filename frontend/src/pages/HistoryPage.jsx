import { useCallback, useEffect, useState } from "react";
import { deleteRun, fetchRuns } from "../api.js";
import {
  formatDate,
  paceLabel,
  secondsToClock,
  weekdayShort,
} from "../format.js";
import { Thinking } from "../components/ui.jsx";
import RunCharts from "../components/RunCharts.jsx";

function runTags(run) {
  const tags = [];
  if (run.effort) tags.push(`${run.effort} effort`);
  if (run.feel) tags.push(`felt ${run.feel}`);
  if (run.source === "screenshot") tags.push("imported");
  return tags.join(" · ");
}

function RunRow({ run, confirming, deleting, onArm, onCancel, onDelete }) {
  return (
    <li className="run-row">
      <span className="run-date">
        {weekdayShort(run.date)} {formatDate(run.date)}
      </span>
      <b className="run-km">{run.distance_km} km</b>
      <span className="run-stat">{secondsToClock(run.duration_seconds)}</span>
      <span className="run-pace">{paceLabel(run.avg_pace_sec_per_km)}</span>
      <span className="run-tags">{runTags(run)}</span>
      {confirming ? (
        <span className="run-confirm">
          <button
            className="run-delete armed"
            onClick={onDelete}
            disabled={deleting}
          >
            {deleting ? "Removing…" : "Yes, remove"}
          </button>
          <button className="run-delete" onClick={onCancel} disabled={deleting}>
            Keep
          </button>
        </span>
      ) : (
        <button className="run-delete" onClick={onArm}>
          Remove
        </button>
      )}
      {run.notes && <p className="run-notes">{run.notes}</p>}
    </li>
  );
}

export default function HistoryPage({ reload, setToast }) {
  const [runs, setRuns] = useState(null);
  const [error, setError] = useState("");
  const [confirmingId, setConfirmingId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const load = useCallback(async () => {
    try {
      setRuns(await fetchRuns(90));
      setError("");
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (run) => {
    setDeletingId(run.id);
    try {
      await deleteRun(run.id);
      setToast({
        title: "Run removed",
        message: `${formatDate(run.date)} · ${run.distance_km} km is out of your history.`,
      });
      await load();
      await reload();
    } catch (err) {
      setToast({ title: "Could not remove the run", message: err.message });
    } finally {
      setDeletingId(null);
      setConfirmingId(null);
    }
  };

  const totalKm = runs
    ? runs.reduce((sum, run) => sum + run.distance_km, 0)
    : 0;

  return (
    <>
      <section className="page-heading">
        <p className="eyebrow">
          Last 90 days
          {runs?.length
            ? ` / ${runs.length} run${runs.length === 1 ? "" : "s"} · ${totalKm.toFixed(1)} km`
            : ""}
        </p>
        <h1>Every run, on the record.</h1>
        <p className="lede">
          This is the history your coach reads before every replan. Remove
          anything that doesn’t belong.
        </p>
      </section>

      {error && (
        <div className="error-block">
          <p className="error">{error}</p>
          <button className="choice" onClick={load}>
            Retry
          </button>
        </div>
      )}

      {!runs && !error && <Thinking label="Loading your history…" />}

      {runs && runs.length === 0 && (
        <section className="card empty-state">
          <p className="eyebrow">No runs yet</p>
          <p className="lede">
            Log your first run or import screenshots — every run here shapes
            your plan.
          </p>
          <a className="text-button" href="#/">
            Go log a run →
          </a>
        </section>
      )}

      {runs && <RunCharts runs={runs} />}

      {runs && runs.length > 0 && (
        <section className="card">
          <ul className="run-rows">
            {runs.map((run) => (
              <RunRow
                key={run.id}
                run={run}
                confirming={confirmingId === run.id}
                deleting={deletingId === run.id}
                onArm={() => setConfirmingId(run.id)}
                onCancel={() => setConfirmingId(null)}
                onDelete={() => remove(run)}
              />
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
