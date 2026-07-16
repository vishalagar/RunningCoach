import { useRef, useState } from 'react'
import { confirmImport, uploadScreenshots } from '../api.js'
import { durationToInput, paceLabel, parseDuration, todayISO } from '../format.js'
import { Thinking } from './ui.jsx'

const MAX_FILES = 5

// Extraction rows become editable drafts; only complete rows can be confirmed.
function toDraft(row, index) {
  return {
    key: index,
    date: row.date || '',
    dateConfidence: row.date_confidence || 'unknown',
    distance: row.distance_km == null ? '' : String(row.distance_km),
    duration: durationToInput(row.duration_seconds),
    sourceApp: row.source_app_guess || '',
    warnings: row.warnings || [],
  }
}

function draftProblems(draft) {
  const problems = []
  if (!draft.date) problems.push('date missing')
  if (!draft.distance || Number(draft.distance) <= 0) problems.push('distance missing')
  const seconds = parseDuration(draft.duration)
  if (seconds === null || seconds <= 60) problems.push('time missing')
  return problems
}

export default function ImportModal({ onClose, onConfirmed }) {
  const [phase, setPhase] = useState('pick') // pick | reading | review | confirming
  const [files, setFiles] = useState([])
  const [importId, setImportId] = useState(null)
  const [drafts, setDrafts] = useState([])
  const [unreadable, setUnreadable] = useState([])
  const [error, setError] = useState('')
  const inputRef = useRef(null)

  const pickFiles = (fileList) => {
    const picked = Array.from(fileList).slice(0, MAX_FILES)
    setFiles(picked)
    setError('')
  }

  const upload = async () => {
    if (!files.length) return
    setPhase('reading')
    setError('')
    try {
      const result = await uploadScreenshots(files)
      setImportId(result.import_id)
      setDrafts(result.extracted_runs.map(toDraft))
      setUnreadable(result.unreadable_images || [])
      setPhase('review')
    } catch (err) {
      setError(err.message)
      setPhase('pick')
    }
  }

  const updateDraft = (key, field, value) => {
    setDrafts((current) => current.map((draft) => (draft.key === key ? { ...draft, [field]: value } : draft)))
  }

  const removeDraft = (key) => setDrafts((current) => current.filter((draft) => draft.key !== key))

  const readyRows = drafts.filter((draft) => draftProblems(draft).length === 0)

  const confirm = async () => {
    setPhase('confirming')
    setError('')
    try {
      const result = await confirmImport(importId, readyRows.map((draft) => ({
        date: draft.date,
        distance_km: Number(draft.distance),
        duration_seconds: parseDuration(draft.duration),
      })))
      onConfirmed(result)
    } catch (err) {
      setError(err.message)
      setPhase('review')
    }
  }

  return (
    <div className="modal-backdrop">
      <div className="log-modal import-modal">
        <button type="button" className="close" onClick={onClose} aria-label="Close">×</button>
        <p className="eyebrow">Bring your history</p>
        <h2>Upload run screenshots.</h2>

        {phase === 'pick' && (
          <>
            <p className="form-hint">Up to {MAX_FILES} screenshots from Strava, Nike Run Club, Garmin, or a watch summary. JPEG, PNG, or WebP.</p>
            <input
              ref={inputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              hidden
              onChange={(e) => pickFiles(e.target.files)}
            />
            <button type="button" className="dropzone" onClick={() => inputRef.current?.click()}>
              {files.length ? `${files.length} screenshot${files.length > 1 ? 's' : ''} selected` : 'Choose screenshots'}
            </button>
            {files.length > 0 && (
              <ul className="file-list">
                {files.map((file) => <li key={file.name}>{file.name}</li>)}
              </ul>
            )}
            {error && (
              <div className="error-block">
                <p className="error">{error}</p>
                <button type="button" className="choice" onClick={upload}>Retry</button>
              </div>
            )}
            <button className="primary" disabled={!files.length} onClick={upload}>Read my runs <span>→</span></button>
          </>
        )}

        {phase === 'reading' && <Thinking label="Coach is reading your screenshots…" />}

        {(phase === 'review' || phase === 'confirming') && (
          <>
            <p className="form-hint">
              Check what the coach read. Fix anything highlighted, remove rows that aren't runs, then confirm.
              {unreadable.length > 0 && ` ${unreadable.length} image${unreadable.length > 1 ? 's' : ''} couldn't be read.`}
            </p>
            {drafts.length === 0 && <p className="error">No runs found in those screenshots. Close and try clearer images.</p>}
            <div className="review-table" role="table" aria-label="Extracted runs">
              {drafts.map((draft) => {
                const problems = draftProblems(draft)
                const paceSeconds = problems.length === 0
                  ? Math.round(parseDuration(draft.duration) / Number(draft.distance))
                  : null
                return (
                  <div key={draft.key} className={problems.length ? 'review-row attention' : 'review-row'} role="row">
                    <div className="review-fields">
                      <label>Date
                        <input type="date" max={todayISO()} value={draft.date} onChange={(e) => updateDraft(draft.key, 'date', e.target.value)} />
                      </label>
                      <label>Distance, km
                        <input type="number" step="0.01" min="0.1" value={draft.distance} onChange={(e) => updateDraft(draft.key, 'distance', e.target.value)} />
                      </label>
                      <label>Time
                        <input placeholder="36:20" value={draft.duration} onChange={(e) => updateDraft(draft.key, 'duration', e.target.value)} />
                      </label>
                      <span className="review-pace">{paceSeconds ? paceLabel(paceSeconds) : '—'}</span>
                      <button type="button" className="text-button" onClick={() => removeDraft(draft.key)}>Remove</button>
                    </div>
                    {(problems.length > 0 || draft.warnings.length > 0 || draft.dateConfidence !== 'exact') && (
                      <p className="review-warnings">
                        {problems.length > 0 && `Needs: ${problems.join(', ')}. `}
                        {draft.dateConfidence === 'inferred' && 'Date was inferred — double-check it. '}
                        {draft.dateConfidence === 'unknown' && 'Date could not be read. '}
                        {draft.warnings.join(' ')}
                        {draft.sourceApp && ` (Looks like ${draft.sourceApp}.)`}
                      </p>
                    )}
                  </div>
                )
              })}
            </div>
            {error && (
              <div className="error-block">
                <p className="error">{error}</p>
                <button type="button" className="choice" onClick={confirm}>Retry</button>
              </div>
            )}
            <button className="primary" disabled={phase === 'confirming' || readyRows.length === 0} onClick={confirm}>
              {phase === 'confirming' ? 'Coach is thinking…' : `Add ${readyRows.length} run${readyRows.length === 1 ? '' : 's'} to my history`} <span>→</span>
            </button>
          </>
        )}
      </div>
    </div>
  )
}
