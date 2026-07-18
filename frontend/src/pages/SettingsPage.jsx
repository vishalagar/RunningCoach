import { useState } from 'react'
import { deleteAccount, updateProfile } from '../api.js'

const PERSONALITIES = [
  { key: 'steady', name: 'Steady Sam', line: '“Good week. Keep the easy days easy — that’s where the race is built.”' },
  { key: 'hype', name: 'Hype Coach', line: '“SIX K AT 5:52?! You’re COOKING! 🔥 Recovery day tomorrow — champions rest hard too.”' },
  { key: 'drill', name: 'The Sarge', line: '“You skipped Tuesday. The plan noticed. Easy 5k tomorrow — show up.”' },
  { key: 'data', name: 'The Analyst', line: '“Long-run pace −12 s/km over 3 weeks. Prediction moves to 2:07, medium confidence.”' },
]

export default function SettingsPage({ user, onUserUpdated, onLogout, setToast }) {
  const [form, setForm] = useState({ name: user.name, city: user.city, timezone: user.timezone, coach_personality: user.coach_personality })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [signingOut, setSigningOut] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [confirmationEmail, setConfirmationEmail] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [accountError, setAccountError] = useState('')

  const save = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      const updated = await updateProfile(form)
      onUserUpdated(updated)
      setToast({ title: 'Settings saved', message: 'Your coach will use these from the next check-in.' })
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const signOut = async () => {
    setSigningOut(true)
    setAccountError('')
    try {
      await onLogout()
    } catch (err) {
      setAccountError(err.message)
      setSigningOut(false)
    }
  }

  const removeAccount = async (event) => {
    event.preventDefault()
    setDeleting(true)
    setAccountError('')
    try {
      await deleteAccount(confirmationEmail)
      await onLogout()
    } catch (err) {
      setAccountError(err.message)
      setDeleting(false)
    }
  }

  return (
    <>
      <section className="page-heading">
        <p className="eyebrow">Settings</p>
        <h1>Make it yours.</h1>
      </section>
      <form className="settings-form card" onSubmit={save}>
        <div className="two-col">
          <label>Name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>City <span>used for weather</span><input required value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></label>
        </div>
        <label>Timezone<input required value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} /></label>

        <fieldset className="personality-picker">
          <legend>Coach personality</legend>
          <div className="personality-grid">
            {PERSONALITIES.map((personality) => (
              <button
                type="button"
                key={personality.key}
                className={form.coach_personality === personality.key ? 'personality-card active' : 'personality-card'}
                onClick={() => setForm({ ...form, coach_personality: personality.key })}
              >
                <b>{personality.name}</b>
                <p>{personality.line}</p>
              </button>
            ))}
          </div>
        </fieldset>

        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={saving}>{saving ? 'Saving…' : 'Save settings'} <span>→</span></button>
      </form>
      <section className="card account-action-card">
        <div>
          <p className="eyebrow">Session</p>
          <h2>Signed in as {user.email}</h2>
          <p className="form-hint">End this browser session whenever you are finished training.</p>
        </div>
        <button type="button" className="signout-button" onClick={signOut} disabled={signingOut}>
          {signingOut ? 'Signing out…' : 'Sign out'} <span>→</span>
        </button>
      </section>

      <section className={deleteOpen ? 'card danger-zone open' : 'card danger-zone'}>
        <div className="danger-zone-heading">
          <div>
            <p className="eyebrow">Danger zone</p>
            <h2>Delete your account</h2>
            <p className="form-hint">This permanently removes your runs, plans, coach data, and uploads. If you lead a group, its longest-standing remaining runner becomes leader.</p>
          </div>
          {!deleteOpen && (
            <button type="button" className="danger-button" onClick={() => setDeleteOpen(true)}>
              Delete account
            </button>
          )}
        </div>
        {deleteOpen && (
          <form className="delete-account-form" onSubmit={removeAccount}>
            <label>
              Type <b>{user.email}</b> to confirm
              <input
                type="email"
                autoComplete="off"
                required
                value={confirmationEmail}
                onChange={(event) => setConfirmationEmail(event.target.value)}
              />
            </label>
            <div className="danger-actions">
              <button
                type="submit"
                className="danger-button solid"
                disabled={deleting || confirmationEmail.trim().toLowerCase() !== user.email.toLowerCase()}
              >
                {deleting ? 'Deleting account…' : 'Permanently delete account'}
              </button>
              <button
                type="button"
                className="text-button"
                disabled={deleting}
                onClick={() => { setDeleteOpen(false); setConfirmationEmail(''); setAccountError('') }}
              >
                Keep my account
              </button>
            </div>
          </form>
        )}
        {accountError && <p className="error">{accountError}</p>}
      </section>
    </>
  )
}
