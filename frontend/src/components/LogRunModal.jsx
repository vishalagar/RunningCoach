import { useState } from 'react'
import { createRun } from '../api.js'
import { parseDuration, todayISO } from '../format.js'

const EFFORTS = ['easy', 'moderate', 'hard']
const FEELS = ['great', 'ok', 'tired', 'rough']

export default function LogRunModal({ onClose, onSaved }) {
  const [form, setForm] = useState({ date: todayISO(), distance_km: '', duration: '', effort: 'easy', feel: 'ok', notes: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [durationError, setDurationError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    const durationSeconds = parseDuration(form.duration)
    if (durationSeconds === null || durationSeconds <= 60) {
      setDurationError('Enter the time as mm:ss, like 36:20.')
      return
    }
    setDurationError('')
    setLoading(true)
    setError('')
    try {
      const result = await createRun({
        date: form.date,
        distance_km: Number(form.distance_km),
        duration_seconds: durationSeconds,
        effort: form.effort,
        feel: form.feel,
        notes: form.notes || null,
      })
      onSaved(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="modal-backdrop">
      <form className="log-modal" onSubmit={submit}>
        <button type="button" className="close" onClick={onClose} aria-label="Close">×</button>
        <p className="eyebrow">Log the work</p>
        <h2>How did it go?</h2>
        <div className="two-col">
          <label>Date<input type="date" max={todayISO()} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
          <label>Distance, km<input required type="number" step="0.01" min="0.5" value={form.distance_km} onChange={(e) => setForm({ ...form, distance_km: e.target.value })} /></label>
        </div>
        <label>Duration <span>mm:ss</span>
          <input required placeholder="36:20" value={form.duration} onChange={(e) => setForm({ ...form, duration: e.target.value })} />
        </label>
        {durationError && <p className="error">{durationError}</p>}
        <fieldset>
          <legend>Effort</legend>
          {EFFORTS.map((value) => (
            <button type="button" key={value} className={form.effort === value ? 'choice active' : 'choice'} onClick={() => setForm({ ...form, effort: value })}>{value}</button>
          ))}
        </fieldset>
        <fieldset>
          <legend>How did you feel?</legend>
          {FEELS.map((value) => (
            <button type="button" key={value} className={form.feel === value ? 'choice active' : 'choice'} onClick={() => setForm({ ...form, feel: value })}>{value}</button>
          ))}
        </fieldset>
        <label>Anything worth noting? <span>optional</span><textarea value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></label>
        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={loading}>{loading ? 'Coach is thinking…' : 'Save run & check in'} <span>→</span></button>
      </form>
    </div>
  )
}
