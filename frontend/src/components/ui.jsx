// Small shared presentational pieces.

export function Logo() {
  return (
    <div className="brand">
      <span className="brand-mark" aria-hidden="true">PC</span>
      <span>PaceCoach</span>
    </div>
  )
}

export function Toast({ toast, onDismiss }) {
  if (!toast) return null
  return (
    <div className="toast" role="status">
      <button onClick={onDismiss} aria-label="Dismiss">×</button>
      <p className="eyebrow">{toast.title}</p>
      <p>{toast.message}</p>
    </div>
  )
}

export function Thinking({ label }) {
  return (
    <div className="thinking" role="status">
      <span className="thinking-dot" aria-hidden="true" />
      {label}
    </div>
  )
}

export function StatusMark({ status }) {
  const marks = { completed: ['✓', 'Done'], missed: ['✗', 'Missed'], skipped: ['—', 'Skipped'], upcoming: ['○', 'Upcoming'] }
  const [glyph, label] = marks[status] || marks.upcoming
  return <i className={`status-mark ${status}`} title={label}>{glyph}</i>
}
