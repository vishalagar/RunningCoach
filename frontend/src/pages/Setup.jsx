import { useState } from 'react'
import { createGoal } from '../api.js'
import { Logo } from '../components/ui.jsx'

const DISTANCE_PRESETS = [
  { label: '5K', km: 5 },
  { label: '10K', km: 10 },
  { label: 'Half · 21.1K', km: 21.1 },
  { label: 'Marathon · 42.2K', km: 42.2 },
]

export default function Setup({ onCreated }) {
  const [form, setForm] = useState({ race_name: 'My next half marathon', distance_km: '21.1', race_date: '2026-09-26', target_time: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      await createGoal({
        race_name: form.race_name,
        distance_km: Number(form.distance_km),
        race_date: form.race_date,
        target_time_seconds: form.target_time ? Number(form.target_time) * 60 : null,
      })
      onCreated()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="setup-shell">
      <div className="setup-card">
        <Logo />
        <p className="eyebrow">Set the finish line</p>
        <h1>What are we training for?</h1>
        <form onSubmit={submit} className="setup-form">
          <label>Race name<input value={form.race_name} onChange={(e) => setForm({ ...form, race_name: e.target.value })} /></label>
          <div className="chips">
            {DISTANCE_PRESETS.map((preset) => (
              <button
                type="button"
                key={preset.km}
                className={Number(form.distance_km) === preset.km ? 'choice active' : 'choice'}
                onClick={() => setForm({ ...form, distance_km: String(preset.km) })}
              >{preset.label}</button>
            ))}
          </div>
          <div className="two-col">
            <label>Distance, km<input type="number" step="0.1" min="1" value={form.distance_km} onChange={(e) => setForm({ ...form, distance_km: e.target.value })} /></label>
            <label>Race date<input type="date" value={form.race_date} onChange={(e) => setForm({ ...form, race_date: e.target.value })} /></label>
          </div>
          <label>Target time, minutes <span>optional</span><input type="number" min="1" placeholder="e.g. 125" value={form.target_time} onChange={(e) => setForm({ ...form, target_time: e.target.value })} /></label>
          {error && <p className="error">{error}</p>}
          <button className="primary" disabled={loading}>{loading ? 'Coach is building…' : 'Build my plan'} <span>→</span></button>
          <p className="form-hint">You can upload screenshots of past runs right after — the plan sharpens with history.</p>
        </form>
      </div>
    </main>
  )
}
