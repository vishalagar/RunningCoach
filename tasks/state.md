# PaceCoach — Session State (2026-07-15)

> **Newer notes exist:** see `tasks/session-2026-07-16.md` for the latest session (backend router
> split, GPT-5.6 tool-calling agent, screenshot import UI, plan/coach/settings pages, pytest
> fixtures). Read that file first.

Read this file before changing the project. It is the handoff for the next development session.

## Product and current visual decision

PaceCoach is a hackathon MVP for an adaptive running coach: a runner sets a race goal, logs or imports training history, receives a versioned plan, a finish-time estimate, and an explanation whenever the coach replans.

The approved UI direction is **premium athletic performance**: near-black/carbon surfaces, warm-white text, and a restrained ember-orange accent. It is an original PaceCoach look that takes only broad athletic confidence as inspiration; do **not** use Nike trademarks, logo, copy, or campaign imagery. The current UI uses the readable `Sora` font and intentionally avoids tiny utility text and vivid full-screen colour blocks.

## Last session summary

- Created the Python 3.12 Conda environment at `.conda` and installed the FastAPI/backend dependencies.
- Added a P0 FastAPI backend with cookie-session login, goals, manual runs, plan versions, predictions, coach notes, and screenshot-import API endpoints.
- Added an idempotent demo seed for `demo@pacecoach.app`, a Bengaluru Half Marathon goal, and realistic run history.
- Implemented a deterministic conservative planner/prediction baseline. It creates a new `Plan`, `Prediction`, and `CoachNote` when a goal is created, a run is logged, or the user checks in.
- Added optional GPT-5.6 structured-output calls for coach wording and screenshot extraction. The app still works for the seeded/manual path when no API key is configured.
- Built a React/Vite single-page UI: login, goal setup, dashboard, prediction trend, seven-day workout strip, coach check-in, and manual run modal.
- Reskinned the UI several times after user feedback. The final active theme is the black/ember premium theme in `frontend/src/styles.css`.
- Updated `pacecoach-spec.md` with a P0-first delivery strategy and implementation guardrails.

## Current status

| Area | Status | Notes |
|---|---|---|
| Manual demo loop | Working | Login → seeded dashboard → log a run/check in → new plan version, note, and prediction. |
| Goal setup | Working | Creates one active goal and initial plan. |
| Screenshot extraction API | Backend-only | `POST /api/imports` and confirmation endpoint exist; the user cannot yet access this flow in the UI. |
| GPT-5.6 at runtime | Partial | Vision uses GPT structured output; coach call only improves deterministic copy, not the specified tool-calling planner. |
| Weather and missed-workout logic | Not started | Required P1 / planned core-agent behavior. |
| Full plan/history UI | Not started | Dashboard shows only the upcoming seven workouts and current plan metadata. |
| Automated tests | Not present | Only ad-hoc TestClient checks were run during development. |
| Deployment | Not started | FastAPI does not yet serve Vite `dist/`; no Railway/Render config, persistent-volume plan, or public URL. |
| Git repository | Missing | `git log` and `git branch` report “not a git repository”; initialize Git before making this submission-ready. |

**Phase:** P0 is partially complete. The manual demo is usable, but the screenshot-review UI and a genuine GPT coach loop are blocking P0 completion against `pacecoach-spec.md`.

**Last working commit:** N/A — no Git repository has been initialized.

**Branch:** N/A.

**Deployed:** No. Local-only at `http://127.0.0.1:5173/` while the dev servers are running.

## Immediate next steps (in order)

1. **Complete the screenshot import/review experience.**
   - Add a frontend entry point (dashboard action or dedicated route) for 1–5 JPEG/PNG/WebP screenshots.
   - Call `POST /api/imports`, render extracted rows with warnings, allow the runner to edit/remove rows, then call `POST /api/imports/{id}/confirm`.
   - Show a useful failed-AI state and retry control. Add two or three sample screenshots for the demo path.
   - Harden the backend at the same time: resize/compress before the GPT call, cap aggregate request size, catch non-`RuntimeError` OpenAI failures, and retain a clear `failed` import status.

2. **Turn GPT-5.6 into the actual coach engine, not copy polish.**
   - Refactor `backend/app/agent/loop.py` into the tool-calling/structured-result loop described in `pacecoach-spec.md` §5.
   - Add state-reading tools, staged plan/prediction proposals, server-side validation, a bounded deterministic baseline, and atomic persistence.
   - Keep the deterministic planner as a no-key fallback for the demo, but clearly label the GPT path in the README and demo.
   - Add the per-user in-process lock / idempotency protection so simultaneous requests cannot create duplicate plan versions.

3. **Close important training-loop gaps.**
   - Match logged runs to planned workouts and mark statuses (`completed`, `missed`, `skipped`); today every displayed workout remains `upcoming`.
   - Add a full active-plan page and plan-version history. The spec calls for a readable full-plan view, not only seven days.
   - Add Open-Meteo weather retrieval with short timeout, cache/fallback, then use it in coach decisions. Add city/lat/lon handling before invoking it.
   - Add explicit pain/rough-feel safety handling and a user-facing “not medical advice / seek professional help for pain” state.

4. **Make it submission-ready.**
   - Initialize Git, make an initial commit, then create the required public/private shared repository.
   - Add pytest API coverage and a small frontend smoke test for login, goal creation, manual run, plan versioning, import confirmation, and API-key failure handling.
   - Serve `frontend/dist` from FastAPI in production or configure an equivalent single-service deployment; add Railway/Render config and verify SQLite persistence with a volume.
   - Set a non-default `SECRET_KEY`, configure production CORS/origins, and confirm `OPENAI_API_KEY` is available only server-side.
   - Prepare the README, sample data, demo script, and <3 minute video before the Build Week deadline in `pacecoach-spec.md`.

## Known issues and technical debt

### Must fix before demo/submission

- **No screenshot import UI:** backend endpoints exist but this is the product’s “wow” flow and cannot be demonstrated through the application today.
- **Coach is not a full GPT tool-calling agent:** `run_coach_agent()` deterministically generates the plan. `_openai_copy()` only rewrites plan rationale/note/prediction explanation when `OPENAI_API_KEY` is set. This may not satisfy the hackathon rule that GPT-5.6 is the runtime engine.
- **No deployment path:** `backend/app/main.py` does not mount `frontend/dist` as static files, and there is no deploy configuration or public URL.
- **No committed test suite:** regression risk is high because replanning mutates user-facing state.
- **No Git repository:** required submission/review workflow cannot begin until initialized.

### Backend gaps / risks

- `POST /api/imports` accepts up to 10 MB per image but does not resize/compress images or enforce an aggregate cap before converting them to base64. Large uploads can be slow and costly.
- `create_import()` catches only `RuntimeError`; transport/API/JSON failures from `extract_runs()` can produce a 500 rather than a controlled failed-import response.
- The imported-run model does not retain a foreign key back to `ScreenshotImport`, although the original spec calls for it.
- `get_runs(days_back=...)` deliberately ignores `days_back`; it returns all runs and needs pagination/filtering once histories grow.
- The session/login flow is intentionally hackathon-grade: any user who knows an email can sign in. It has no password or magic link, CSRF protection, rate limiting, or secure production secret by default.
- `Settings.database_url` is relative (`sqlite:///./pacecoach.db`). Run the backend from `backend/` as documented; running it from another working directory can create a different database file.
- CORS only permits `http://localhost:5173`; the Vite proxy makes current local UI work, but production origins must be configured.
- `Base.metadata.create_all()` is acceptable for the MVP, but no migrations exist. Schema changes can silently fail or require a fresh database.
- Weather, chat, personalities, user settings, missed-workout reconciliation, and background scheduling are not implemented.

### Frontend gaps / risks

- The frontend is a single large `frontend/src/main.jsx` file with no router, page boundaries, API client tests, or error boundary. Split it before adding import/history/chat flows.
- The dashboard only displays the current seven future workouts. It does not show all plan weeks, historical plan versions, workout completion, imported activities, or prediction history beyond the sparkline.
- A malformed duration in the log modal can become `NaN` before the API request; validate and show a field error client-side.
- UI uses a Google-hosted Sora font. Add a robust system-font fallback (already present) or self-host if offline/demo reliability becomes a concern.
- The newest UI must remain readable: keep body and supporting text at the current readable scale; do not reintroduce compressed fonts, tiny labels, large bright full-screen accent colours, or third-party brand assets.

## Verified checks

- `npm run build` passed on 2026-07-15 after the final black/ember UI update.
- Browser visual review passed for login/dashboard and the final premium theme at `http://127.0.0.1:5173/`.
- Earlier session checks passed: `python -m compileall -q backend`, demo seed, health/login/goal/plan API calls via FastAPI `TestClient`, and a manual `POST /api/runs` replan flow.
- Do **not** assume screenshot extraction was end-to-end tested: it needs a real `OPENAI_API_KEY` and a frontend review path.

## Key files

| File / directory | Purpose |
|---|---|
| `pacecoach-spec.md` | Source spec, hackathon constraints, P0/P1 scope, agent/vision design. Keep it aligned with implementation. |
| `backend/app/main.py` | All current FastAPI routes and session authentication. |
| `backend/app/agent/loop.py` | Deterministic plan/prediction logic and optional GPT copy structured output. Main refactor target. |
| `backend/app/agent/vision.py` | GPT-5.6 structured screenshot extraction. |
| `backend/app/models.py` / `schemas.py` | SQLAlchemy data model and API validation. |
| `backend/seed.py` | Resets the demo user’s core training data and regenerates its initial plan. |
| `backend/.env.example` | Required server environment variables. Never commit a populated `.env`. |
| `frontend/src/main.jsx` | Entire current React application and API calls. |
| `frontend/src/styles.css` | Approved black/ember premium UI theme; modify carefully. |
| `README.md` | Local setup; update it after import UI, tests, and deployment are implemented. |
| `.gitignore` | Excludes `.conda`, local DB, uploads, secrets, caches, and frontend build dependencies. |

## Environment and local runbook

### Environment

- Conda environment: `/Users/vishal/Desktop/Desktop/Codex_running_coach/.conda` (Python 3.12).
- Backend dependencies: `backend/requirements.txt`.
- Frontend dependencies are already installed under `frontend/node_modules`.
- Copy `backend/.env.example` to `backend/.env` and set `OPENAI_API_KEY` to enable real vision and GPT wording. Keep `SECRET_KEY` non-default before any deployment.
- Default GPT model in `backend/app/config.py` is `gpt-5.6`.

### Start locally from the project root

```bash
cd backend
../.conda/bin/python seed.py          # optional; resets only the demo user’s core training data
../.conda/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/`. Use `demo@pacecoach.app`; any name signs into the seeded account.

At handoff, local services were still listening on `127.0.0.1:8000` (API) and `127.0.0.1:5173` (Vite). Check before starting duplicates with:

```bash
lsof -nP -iTCP:8000 -iTCP:5173 -sTCP:LISTEN
```

## Suggested first prompt for the next session

> Read `tasks/state.md` and `pacecoach-spec.md`. Keep the current black/ember premium PaceCoach theme. First implement the screenshot upload and editable review/confirm flow end-to-end, including safe image preprocessing and error/retry UI. Do not remove the working manual logging demo path. Add focused tests as you work.
