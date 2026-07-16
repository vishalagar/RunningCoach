import { useEffect, useRef, useState } from 'react'
import { fetchChat, fetchNotes, sendChat } from '../api.js'
import { formatDate } from '../format.js'
import { Thinking } from '../components/ui.jsx'

function ChatThread({ reload }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef(null)

  useEffect(() => {
    fetchChat().then(setMessages).catch((err) => setError(err.message))
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages, sending])

  const submit = async (event) => {
    event.preventDefault()
    const message = input.trim()
    if (!message || sending) return
    setInput('')
    setSending(true)
    setError('')
    setMessages((current) => [...current, { id: `local-${Date.now()}`, role: 'user', content: message }])
    try {
      const turn = await sendChat(message)
      setMessages((current) => [
        ...current,
        { id: `coach-${Date.now()}`, role: 'coach', content: turn.chat_reply || turn.coach_note },
        ...(turn.plan_changed ? [{ id: `sys-${Date.now()}`, role: 'system', content: `Plan updated to v${turn.plan_version}`, planVersion: turn.plan_version }] : []),
      ])
      if (turn.plan_changed) await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="chat-shell">
      <div className="chat-thread">
        {messages.length === 0 && !error && (
          <p className="form-hint">Ask anything — “I’m travelling Thursday to Sunday”, “my knee hurts”, “can I hit 2 hours?”</p>
        )}
        {messages.map((message) =>
          message.role === 'system' ? (
            <div key={message.id} className="chat-system">
              {message.content} — <a href="#/plan">view plan</a>
            </div>
          ) : (
            <div key={message.id} className={`chat-bubble ${message.role}`}>{message.content}</div>
          ),
        )}
        {sending && <Thinking label="Coach is thinking…" />}
        {error && <p className="error">{error}</p>}
        <div ref={endRef} />
      </div>
      <form className="chat-input" onSubmit={submit}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Tell your coach what’s going on…"
          aria-label="Message to coach"
        />
        <button className="primary" disabled={sending || !input.trim()}>Send</button>
      </form>
    </div>
  )
}

function NotesFeed() {
  const [notes, setNotes] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchNotes(30).then(setNotes).catch((err) => setError(err.message))
  }, [])

  if (error) return <p className="error">{error}</p>
  if (!notes) return <Thinking label="Loading notes…" />
  return (
    <ol className="notes-feed">
      {notes.map((note) => (
        <li key={note.id} className="history-item">
          <div className="history-meta">
            <span>{note.trigger.replace('_', ' ')}</span>
            <span>{formatDate(note.created_at.slice(0, 10), { month: 'short', day: 'numeric' })}</span>
          </div>
          <p>{note.message}</p>
        </li>
      ))}
    </ol>
  )
}

export default function CoachPage({ reload }) {
  const [tab, setTab] = useState('chat')
  return (
    <>
      <section className="page-heading">
        <p className="eyebrow">Your coach</p>
        <h1>Talk it through.</h1>
        <div className="tab-row" role="tablist">
          <button role="tab" aria-selected={tab === 'chat'} className={tab === 'chat' ? 'tab active' : 'tab'} onClick={() => setTab('chat')}>Chat</button>
          <button role="tab" aria-selected={tab === 'notes'} className={tab === 'notes' ? 'tab active' : 'tab'} onClick={() => setTab('notes')}>Notes</button>
        </div>
      </section>
      {tab === 'chat' ? <ChatThread reload={reload} /> : <NotesFeed />}
    </>
  )
}
