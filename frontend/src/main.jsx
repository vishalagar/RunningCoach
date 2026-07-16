import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import { fetchActiveGoal, fetchActivePlan, fetchMe, fetchNotes, fetchPredictions, logout } from './api.js'
import { Logo, Toast } from './components/ui.jsx'
import Login from './pages/Login.jsx'
import Setup from './pages/Setup.jsx'
import Dashboard from './pages/Dashboard.jsx'
import PlanPage from './pages/PlanPage.jsx'
import CoachPage from './pages/CoachPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'

const NAV = [
  { path: '/', label: 'Today' },
  { path: '/plan', label: 'Plan' },
  { path: '/coach', label: 'Coach' },
  { path: '/settings', label: 'Settings' },
]

function useHashRoute() {
  const [route, setRoute] = useState(() => window.location.hash.slice(1) || '/')
  useEffect(() => {
    const onChange = () => setRoute(window.location.hash.slice(1) || '/')
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

function TopBar({ user, route }) {
  return (
    <header className="topbar">
      <a href="#/" className="brand-link"><Logo /></a>
      <nav className="main-nav" aria-label="Main">
        {NAV.map((item) => (
          <a key={item.path} href={`#${item.path}`} className={route === item.path ? 'nav-link active' : 'nav-link'}>
            {item.label}
          </a>
        ))}
      </nav>
      <span className="runner">Runner / {user.name.split(' ')[0]}</span>
    </header>
  )
}

function App() {
  const route = useHashRoute()
  const [user, setUser] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [needsGoal, setNeedsGoal] = useState(false)
  const [toast, setToast] = useState(null)
  const [loadError, setLoadError] = useState('')

  const reload = useCallback(async () => {
    try {
      const [goal, plan, predictions, notes] = await Promise.all([
        fetchActiveGoal(), fetchActivePlan(), fetchPredictions(), fetchNotes(),
      ])
      setData({ goal, plan, predictions, prediction: predictions.at(-1), notes })
      setNeedsGoal(false)
      setLoadError('')
    } catch (error) {
      if (error.message.includes('Create a race')) {
        setNeedsGoal(true)
      } else {
        setLoadError(error.message)
      }
    }
  }, [])

  useEffect(() => {
    fetchMe()
      .then(async (me) => { setUser(me); await reload() })
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [reload])

  const onLogin = async (me) => {
    setUser(me)
    await reload()
  }

  const onLogout = async () => {
    await logout()
    setUser(null)
    setData(null)
    setNeedsGoal(false)
    window.location.hash = '/'
  }

  if (loading) return <div className="loading"><Logo /><span>Finding your stride…</span></div>
  if (!user) return <Login onLogin={onLogin} />
  if (needsGoal) return <Setup onCreated={reload} />
  if (loadError) return (
    <div className="loading">
      <Logo />
      <span>{loadError}</span>
      <button className="choice" onClick={reload}>Retry</button>
    </div>
  )
  if (!data) return <div className="loading"><Logo /><span>Loading your training…</span></div>

  const page = {
    '/': <Dashboard data={data} reload={reload} setToast={setToast} />,
    '/plan': <PlanPage data={data} />,
    '/coach': <CoachPage reload={reload} />,
    '/settings': (
      <SettingsPage user={user} onUserUpdated={setUser} onLogout={onLogout} setToast={setToast} />
    ),
  }[route] || <Dashboard data={data} reload={reload} setToast={setToast} />

  return (
    <main className="app-shell">
      <TopBar user={user} route={route} />
      {page}
      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </main>
  )
}

createRoot(document.getElementById('root')).render(<App />)
