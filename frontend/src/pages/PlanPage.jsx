import { useEffect, useState } from 'react'
import { fetchPlanHistory } from '../api.js'
import { formatDate, paceLabel, weekdayShort, weekStartISO } from '../format.js'
import { StatusMark } from '../components/ui.jsx'

function groupByWeek(workouts) {
  const weeks = new Map()
  workouts.forEach((workout) => {
    const week = weekStartISO(workout.date)
    if (!weeks.has(week)) weeks.set(week, [])
    weeks.get(week).push(workout)
  })
  return Array.from(weeks.entries()).sort(([a], [b]) => (a < b ? -1 : 1))
}

function WeekSection({ weekStart, workouts }) {
  const totalKm = workouts.reduce((sum, workout) => sum + (workout.distance_km || 0), 0)
  return (
    <section className="plan-week card">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Week of {formatDate(weekStart, { month: 'short', day: 'numeric' })}</p>
        </div>
        <span className="week-total">{totalKm.toFixed(1)} km</span>
      </div>
      <ul className="workout-rows">
        {workouts.map((workout) => (
          <li key={workout.id} className={`workout-row ${workout.status}`}>
            <span className="workout-day">{weekdayShort(workout.date)} {formatDate(workout.date, { day: 'numeric' })}</span>
            <b className="workout-kind">{workout.workout_type}</b>
            <span className="workout-detail">
              {workout.distance_km ? `${workout.distance_km} km` : ''}
              {workout.target_pace_sec_per_km ? ` · ${paceLabel(workout.target_pace_sec_per_km)}` : ''}
            </span>
            <span className="workout-note">{workout.description}</span>
            <StatusMark status={workout.status} />
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function PlanPage({ data }) {
  const { plan } = data
  const [history, setHistory] = useState(null)
  const [historyError, setHistoryError] = useState('')

  useEffect(() => {
    fetchPlanHistory().then(setHistory).catch((err) => setHistoryError(err.message))
  }, [plan.version])

  return (
    <>
      <section className="page-heading">
        <p className="eyebrow">Plan v{plan.version} / {plan.created_by_event.replace('_', ' ')}</p>
        <h1>The whole road to race day.</h1>
        <p className="lede">{plan.rationale}</p>
      </section>

      {groupByWeek(plan.workouts).map(([weekStart, workouts]) => (
        <WeekSection key={weekStart} weekStart={weekStart} workouts={workouts} />
      ))}

      <section className="page-heading history-heading">
        <p className="eyebrow">How the plan evolved</p>
        <h2>Every version, explained.</h2>
      </section>
      {historyError && <p className="error">{historyError}</p>}
      {history && (
        <ol className="plan-history">
          {history.map((version) => (
            <li key={version.id} className={version.status === 'active' ? 'history-item active' : 'history-item'}>
              <div className="history-meta">
                <b>v{version.version}</b>
                <span>{version.created_by_event.replace('_', ' ')}</span>
                <span>{formatDate(version.created_at.slice(0, 10), { month: 'short', day: 'numeric' })}</span>
              </div>
              <p>{version.rationale}</p>
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
