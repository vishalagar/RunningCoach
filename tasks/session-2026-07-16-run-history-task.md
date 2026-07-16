# PaceCoach — Run History UI Task (2026-07-16)

Create a user-facing run-history view. Do not change existing session notes.

## Why

The backend already persists runs and exposes them through `GET /api/runs`,
but the frontend does not fetch or display them. The existing Plan history is
only a list of plan versions; it is not a run log.

## Required implementation

1. Add a **History** destination to the frontend navigation (or an equally
   obvious route linked from the dashboard).
2. Fetch the existing `GET /api/runs?days_back=90` endpoint using the existing
   `fetchRuns` helper in `frontend/src/api.js`.
3. Display newest runs first, with:
   - date;
   - distance in km;
   - duration;
   - average pace;
   - effort/feel and notes when available;
   - a clear empty state.
4. Provide a delete control that calls the existing `DELETE /api/runs/{run_id}`
   endpoint, confirms destructive intent, refreshes the list, and refreshes
   dashboard coach/plan data if a run is removed.
5. Keep the current visual system and mobile layout readable.
6. Add focused frontend/API tests where the project test setup supports them,
   then run the frontend production build and backend tests.

## Useful files

| File | Role |
|---|---|
| `frontend/src/main.jsx` | Hash routes, navigation, app-level data loading. |
| `frontend/src/api.js` | Already exports `fetchRuns`; add a delete helper if needed. |
| `frontend/src/pages/` | Place the new history page here. |
| `backend/app/routers/runs.py` | Existing list, create, and delete endpoints. |
| `frontend/src/styles.css` | Existing visual system. |

## Acceptance check

Log a run, open History, verify its values are shown, delete it with
confirmation, and confirm it disappears and the dashboard reloads correctly.
