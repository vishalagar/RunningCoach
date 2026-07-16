// Formatting and parsing helpers shared across pages.

export function secondsToClock(seconds) {
  if (!seconds && seconds !== 0) return '—'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = Math.round(seconds % 60)
  if (hours > 0) return `${hours}:${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

export function paceLabel(secondsPerKm) {
  if (!secondsPerKm) return '—'
  return `${Math.floor(secondsPerKm / 60)}:${String(secondsPerKm % 60).padStart(2, '0')}/km`
}

// Accepts "36:20" (mm:ss), "1:02:30" (h:mm:ss), or plain minutes "36".
// Returns whole seconds, or null when the input is not a duration.
export function parseDuration(input) {
  const text = String(input || '').trim()
  if (!text) return null
  const parts = text.split(':').map((part) => part.trim())
  if (parts.some((part) => part === '' || !/^\d+$/.test(part))) return null
  const numbers = parts.map(Number)
  if (numbers.length === 1) return numbers[0] * 60
  if (numbers.length === 2) return numbers[0] * 60 + numbers[1]
  if (numbers.length === 3) return numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
  return null
}

export function durationToInput(seconds) {
  if (!seconds) return ''
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  if (hours > 0) return `${hours}:${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

export const todayISO = () => new Date().toISOString().slice(0, 10)

export function formatDate(iso, options = { month: 'short', day: 'numeric' }) {
  if (!iso) return '—'
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, options)
}

export function weekdayShort(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short' })
}

// Monday of the week the ISO date falls in; used to group plan workouts.
export function weekStartISO(iso) {
  const day = new Date(`${iso}T00:00:00`)
  const offset = (day.getDay() + 6) % 7
  day.setDate(day.getDate() - offset)
  return day.toISOString().slice(0, 10)
}
