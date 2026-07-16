import { useState } from 'react'
import { login } from '../api.js'
import { Logo } from '../components/ui.jsx'

export default function Login({ onLogin }) {
  const [email, setEmail] = useState('demo@pacecoach.app')
  const [name, setName] = useState('Demo Runner')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      onLogin(await login(email, name))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-shell">
      <section className="login-copy">
        <Logo />
        <p className="eyebrow">Your training, in stride</p>
        <h1>Make the next<br /><em>run count.</em></h1>
        <p className="lede">A coach that reads your history, plans around your life, and tells you what matters this week.</p>
        <div className="lane-map" aria-hidden="true"><i /><i /><i /><b>21.1</b></div>
      </section>
      <form className="login-card" onSubmit={submit}>
        <p className="eyebrow">Welcome in</p>
        <h2>Start where you are.</h2>
        <label>Email<input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Name<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
        {error && <p className="error">{error}</p>}
        <button className="primary" disabled={loading}>{loading ? 'Getting your plan…' : 'Open my coach'} <span>→</span></button>
        <p className="form-hint">Try the lived-in demo account already filled above.</p>
      </form>
    </main>
  )
}
