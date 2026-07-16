import { useMemo, useState } from 'react'
import { coachCheckin } from '../api.js'
import { formatDate, paceLabel, secondsToClock, todayISO, weekdayShort } from '../format.js'
import ImportModal from '../components/ImportModal.jsx'
import LogRunModal from '../components/LogRunModal.jsx'
import { StatusMark } from '../components/ui.jsx'

function PredictionCard({ prediction, history }) {
  const points = useMemo(() => {
    if (!history?.length) return ''
    const values = history.map((item) => item.predicted_time_seconds)
    const high = Math.max(...values)
    const low = Math.min(...values)
    const spread = Math.max(1, high - low)
    return values
      .map((value, index) => `${index * (180 / Math.max(1, values.length - 1))},${44 - ((value - low) / spread) * 30}`)
      .join(' ')
  }, [history])
  return (
    <section className="prediction card">
      <div className="card-top">
        <p className="eyebrow">Current finish estimate</p>
        <span className={`badge ${prediction?.confidence || 'low'}`}>{prediction?.confidence || 'low'} confidence</span>
      </div>
      <div className="time-row">
        <strong>{secondsToClock(prediction?.predicted_time_seconds)}</strong>
        <svg viewBox="0 0 180 50" role="img" aria-label="Prediction trend">
          <polyline points={points || '0,35 80,28 180,14'} />
        </svg>
      </div>
      <p>{prediction?.top_factor || 'Your estimate will sharpen after a few logged runs.'}</p>
      <p className="disclaimer">An estimate from your training data — not a guarantee, and never medical advice.</p>
    </section>
  )
}

function WeekStrip({ workouts }) {
  const today = todayISO()
  const current = workouts.filter((workout) => workout.date >= today).slice(0, 7)
  return (
    <section className="card week">
      <div className="section-heading">
        <div>
          <p className="eyebrow">The next seven days</p>
          <h2>Train with intent.</h2>
        </div>
        <a className="text-button" href="#/plan">Full plan →</a>
      </div>
      <div className="workouts">
        {current.map((workout) => (
          <article key={workout.id} className={`workout ${workout.workout_type}`}>
            <span>{weekdayShort(workout.date)}</span>
            <b>{workout.workout_type}</b>
            <small>{workout.distance_km ? `${workout.distance_km} km` : '—'}</small>
            <small className="workout-desc" title={workout.description}>{workout.description}</small>
            <StatusMark status={workout.status} />
          </article>
        ))}
      </div>
    </section>
  )
}

export default function Dashboard({ data, reload, setToast }) {
  const [logging, setLogging] = useState(false)
  const [importing, setImporting] = useState(false)
  const [checkingIn, setCheckingIn] = useState(false)
  const { goal, plan, prediction, predictions, notes } = data

  const onRunSaved = async (result) => {
    setLogging(false)
    setToast({ title: 'Coach responded', message: result.turn.coach_note })
    await reload()
  }

  const onImportConfirmed = async (result) => {
    setImporting(false)
    const summary = `${result.created} run${result.created === 1 ? '' : 's'} added${result.skipped ? `, ${result.skipped} duplicate${result.skipped === 1 ? '' : 's'} skipped` : ''}.`
    setToast({
      title: 'History imported',
      message: result.turn ? `${summary} ${result.turn.coach_note}` : summary,
    })
    await reload()
  }

  const checkin = async () => {
    setCheckingIn(true)
    try {
      const turn = await coachCheckin()
      setToast({ title: 'Coach responded', message: turn.coach_note })
      await reload()
    } catch (err) {
      setToast({ title: 'Something went wrong', message: err.message })
    } finally {
      setCheckingIn(false)
    }
  }

  return (
    <>
      <section className="race-hero">
        <span className="hero-distance" aria-hidden="true">{Math.round(goal.distance_km * 10)}</span>
        <p className="eyebrow">Race day / {formatDate(goal.race_date, { month: 'short', day: 'numeric', year: 'numeric' })}</p>
        <div>
          <h1>{goal.race_name}</h1>
          <div className="countdown"><strong>{goal.days_remaining}</strong><span>days<br />to go</span></div>
        </div>
        <p>{goal.distance_km} km <i /> Keep showing up.</p>
      </section>

      <div className="dashboard-grid">
        <PredictionCard prediction={prediction} history={predictions} />
        <section className="coach-note card">
          <p className="eyebrow">Coach’s note <span>/{notes?.[0]?.trigger || 'initial'}</span></p>
          <blockquote>“{notes?.[0]?.message || 'Your coach is ready when you are.'}”</blockquote>
          <button className="quiet-action" onClick={checkin} disabled={checkingIn}>
            {checkingIn ? 'Coach is thinking…' : 'Check in with coach'} <span>→</span>
          </button>
        </section>
      </div>

      <WeekStrip workouts={plan.workouts} />

      <section className="plan-card">
        <div>
          <p className="eyebrow">Plan v{plan.version} / {plan.created_by_event.replace('_', ' ')}</p>
          <h2>One calm week at a time.</h2>
          <p>{plan.rationale}</p>
        </div>
        <div className="plan-meta">
          <span>{plan.workouts.filter((w) => w.workout_type === 'long' && w.status === 'upcoming').length} long runs ahead</span>
          <span>Easy pace: {paceLabel(plan.workouts.find((w) => w.workout_type === 'easy')?.target_pace_sec_per_km)}</span>
          <a className="text-button" href="#/plan">Plan history →</a>
        </div>
      </section>

      <div className="action-bar">
        <button className="log-fab" onClick={() => setLogging(true)}><span>＋</span> Log a run</button>
        <button className="secondary-fab" onClick={() => setImporting(true)}>Upload screenshots</button>
      </div>

      {logging && <LogRunModal onClose={() => setLogging(false)} onSaved={onRunSaved} />}
      {importing && <ImportModal onClose={() => setImporting(false)} onConfirmed={onImportConfirmed} />}
    </>
  )
}
