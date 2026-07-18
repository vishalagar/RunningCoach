// Hand-rolled SVG charts for the run history page: pace trend + weekly volume.
// Single-series each, so identity lives in the card titles, not a legend.
import { useMemo, useState } from "react";
import { dateToISO, formatDate, paceLabel, weekStartISO } from "../format.js";

const W = 560;
const H = 200;
const PAD = { top: 16, right: 16, bottom: 26, left: 52 };
const PLOT_W = W - PAD.left - PAD.right;
const PLOT_H = H - PAD.top - PAD.bottom;
const BASELINE = PAD.top + PLOT_H;

const dayMs = 24 * 60 * 60 * 1000;
const toMs = (iso) => new Date(`${iso}T00:00:00`).getTime();

// Bar anchored flat to the baseline with 4px-rounded top corners.
function roundedBar(x, y, width, height, r = 4) {
  const radius = Math.min(r, height, width / 2);
  return [
    `M ${x} ${y + height}`,
    `V ${y + radius}`,
    `Q ${x} ${y} ${x + radius} ${y}`,
    `H ${x + width - radius}`,
    `Q ${x + width} ${y} ${x + width} ${y + radius}`,
    `V ${y + height}`,
    "Z",
  ].join(" ");
}

function Tooltip({ x, title, lines }) {
  return (
    <div className="chart-tooltip" style={{ left: `${(x / W) * 100}%` }}>
      <b>{title}</b>
      {lines.map((line) => (
        <span key={line}>{line}</span>
      ))}
    </div>
  );
}

export function PaceTrendChart({ runs }) {
  const [hover, setHover] = useState(null);

  const model = useMemo(() => {
    const asc = [...runs].sort((a, b) => (a.date < b.date ? -1 : 1));
    const t0 = toMs(asc[0].date);
    const span = Math.max(dayMs, toMs(asc.at(-1).date) - t0);
    const paces = asc.map((run) => run.avg_pace_sec_per_km);
    const lo = Math.min(...paces) - 15;
    const hi = Math.max(...paces) + 15;
    const points = asc.map((run) => ({
      run,
      x: PAD.left + ((toMs(run.date) - t0) / span) * PLOT_W,
      y: PAD.top + ((hi - run.avg_pace_sec_per_km) / (hi - lo)) * PLOT_H,
    }));
    const fastest = points.reduce((best, p) =>
      p.run.avg_pace_sec_per_km < best.run.avg_pace_sec_per_km ? p : best,
    );
    return { points, lo, hi, fastest, first: asc[0], last: asc.at(-1) };
  }, [runs]);

  const ticks = [0, 0.5, 1].map((f) => ({
    y: PAD.top + f * PLOT_H,
    label: paceLabel(
      Math.round((model.hi - f * (model.hi - model.lo)) / 5) * 5,
    ),
  }));

  const onMove = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * W;
    const nearest = model.points.reduce((best, p) =>
      Math.abs(p.x - x) < Math.abs(best.x - x) ? p : best,
    );
    setHover(nearest);
  };

  return (
    <figure className="chart-card card">
      <figcaption>
        <p className="eyebrow">Pace per run</p>
        <span className="chart-hint">lower is faster</span>
      </figcaption>
      <div className="chart-wrap">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="chart-svg"
          role="img"
          aria-label={`Average pace per run, ${paceLabel(model.first.avg_pace_sec_per_km)} on ${formatDate(model.first.date)} to ${paceLabel(model.last.avg_pace_sec_per_km)} on ${formatDate(model.last.date)}`}
          onMouseMove={onMove}
          onMouseLeave={() => setHover(null)}
        >
          {ticks.map((tick) => (
            <g key={tick.y}>
              <line
                className="chart-grid"
                x1={PAD.left}
                x2={W - PAD.right}
                y1={tick.y}
                y2={tick.y}
              />
              <text
                className="chart-label"
                x={PAD.left - 8}
                y={tick.y + 4}
                textAnchor="end"
              >
                {tick.label}
              </text>
            </g>
          ))}
          <text className="chart-label" x={PAD.left} y={H - 6}>
            {formatDate(model.first.date)}
          </text>
          <text
            className="chart-label"
            x={W - PAD.right}
            y={H - 6}
            textAnchor="end"
          >
            {formatDate(model.last.date)}
          </text>
          {hover && (
            <line
              className="chart-crosshair"
              x1={hover.x}
              x2={hover.x}
              y1={PAD.top}
              y2={BASELINE}
            />
          )}
          <polyline
            className="chart-line"
            points={model.points.map((p) => `${p.x},${p.y}`).join(" ")}
          />
          <circle
            className="chart-dot labeled"
            cx={model.fastest.x}
            cy={model.fastest.y}
            r="4"
          />
          <text
            className="chart-label accent"
            x={Math.min(
              Math.max(model.fastest.x, PAD.left + 52),
              W - PAD.right - 52,
            )}
            y={model.fastest.y - 9}
            textAnchor="middle"
          >
            fastest {paceLabel(model.fastest.run.avg_pace_sec_per_km)}
          </text>
          {hover && (
            <circle className="chart-dot" cx={hover.x} cy={hover.y} r="5" />
          )}
        </svg>
        {hover && (
          <Tooltip
            x={hover.x}
            title={formatDate(hover.run.date)}
            lines={[
              `${hover.run.distance_km} km · ${paceLabel(hover.run.avg_pace_sec_per_km)}`,
            ]}
          />
        )}
      </div>
    </figure>
  );
}

export function WeeklyVolumeChart({ runs }) {
  const [hover, setHover] = useState(null);

  const model = useMemo(() => {
    const byWeek = new Map();
    runs.forEach((run) => {
      const week = weekStartISO(run.date);
      const entry = byWeek.get(week) || { km: 0, count: 0 };
      byWeek.set(week, {
        km: entry.km + run.distance_km,
        count: entry.count + 1,
      });
    });
    const starts = [...byWeek.keys()].sort();
    // Fill calendar gaps so a skipped week shows as a real gap, not a lie.
    // Date-object arithmetic, not UTC ms: toISOString keys are a day off in IST.
    const weeks = [];
    const lastStart = starts.at(-1);
    let cursor = new Date(`${starts[0]}T00:00:00`);
    for (;;) {
      const iso = dateToISO(cursor);
      weeks.push({
        week: iso,
        km: byWeek.get(iso)?.km || 0,
        count: byWeek.get(iso)?.count || 0,
      });
      if (iso >= lastStart) break;
      cursor = new Date(
        cursor.getFullYear(),
        cursor.getMonth(),
        cursor.getDate() + 7,
      );
    }
    const maxKm = Math.max(...weeks.map((w) => w.km));
    const slot = PLOT_W / weeks.length;
    const barW = Math.max(6, slot - Math.max(2, slot * 0.18));
    const bars = weeks.map((entry, i) => ({
      ...entry,
      x: PAD.left + i * slot + (slot - barW) / 2,
      barW,
      y: BASELINE - (entry.km / maxKm) * (PLOT_H - 14),
    }));
    return {
      bars,
      maxKm,
      biggest: bars.reduce((a, b) => (b.km > a.km ? b : a)),
    };
  }, [runs]);

  return (
    <figure className="chart-card card">
      <figcaption>
        <p className="eyebrow">Weekly distance</p>
        <span className="chart-hint">km per week</span>
      </figcaption>
      <div className="chart-wrap">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="chart-svg"
          role="img"
          aria-label={`Weekly distance over ${model.bars.length} weeks, biggest week ${model.biggest.km.toFixed(1)} km`}
          onMouseLeave={() => setHover(null)}
        >
          <line
            className="chart-grid"
            x1={PAD.left}
            x2={W - PAD.right}
            y1={BASELINE}
            y2={BASELINE}
          />
          <text className="chart-label" x={PAD.left} y={H - 6}>
            {formatDate(model.bars[0].week)}
          </text>
          <text
            className="chart-label"
            x={W - PAD.right}
            y={H - 6}
            textAnchor="end"
          >
            {formatDate(model.bars.at(-1).week)}
          </text>
          {model.bars.map((bar) => (
            <g key={bar.week} onMouseEnter={() => setHover(bar)}>
              {/* invisible full-height hit target, wider than the mark */}
              <rect
                x={bar.x - 2}
                y={PAD.top}
                width={bar.barW + 4}
                height={PLOT_H}
                fill="transparent"
              />
              {bar.km > 0 && (
                <path
                  className={
                    hover?.week === bar.week ? "chart-bar hover" : "chart-bar"
                  }
                  d={roundedBar(bar.x, bar.y, bar.barW, BASELINE - bar.y)}
                />
              )}
            </g>
          ))}
          <text
            className="chart-label accent"
            x={model.biggest.x + model.biggest.barW / 2}
            y={model.biggest.y - 7}
            textAnchor="middle"
          >
            {model.biggest.km.toFixed(1)}
          </text>
        </svg>
        {hover && (
          <Tooltip
            x={hover.x + hover.barW / 2}
            title={`Week of ${formatDate(hover.week)}`}
            lines={[
              hover.count
                ? `${hover.km.toFixed(1)} km · ${hover.count} run${hover.count === 1 ? "" : "s"}`
                : "No runs",
            ]}
          />
        )}
      </div>
    </figure>
  );
}

export default function RunCharts({ runs }) {
  if (!runs || runs.length < 2) return null;
  return (
    <div className="history-charts">
      <PaceTrendChart runs={runs} />
      <WeeklyVolumeChart runs={runs} />
    </div>
  );
}
