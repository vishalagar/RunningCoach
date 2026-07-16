# PaceCoach — implementation spec

An AI running coach that reads screenshots of your past runs, builds an adaptive training plan for a target race, predicts your finish time, and re-plans when life (or Bengaluru weather) gets in the way.

Built for OpenAI Build Week (July 13–21, 2026). Track: **Apps for your life**.

**Working name:** PaceCoach (rename freely; codebase uses `pacecoach`).

---

## 0. Hackathon constraints (non-negotiable)

These shape the whole project. Do not drift from them.

1. The project must be **built with Codex** and the majority of core development must happen in a Codex session whose `/feedback` session ID is submitted. Keep development inside one primary session where possible.
2. The product must **use GPT-5.6 at runtime** as its engine (agent loop + vision extraction), not decoratively.
3. Deliverables: working deployed URL, public repo (or private shared with testing@devpost.com and build-week-event@openai.com), README with setup + sample data, <3 min demo video covering both Codex usage and GPT-5.6 usage.
4. Deadline: July 21, 5:00 PM PT (July 22, 5:30 AM IST). All code should be done by July 20 IST; last day is video + README + cleanup.

---

## 0.1 Delivery strategy — MVP first

The product is feasible in the available time only if the end-to-end demo path is complete before secondary features. Build and test this path first:

```
seeded demo login or screenshot upload
  → editable extraction review
  → goal creation
  → coach creates plan + prediction + explanation
  → user logs one run
  → dashboard visibly reflects the coach's adjustment
```

**P0 (must ship):** auth, seeded demo account, goals and manual runs, screenshot import with human review, initial plan generation, prediction, coach note, dashboard, logging a run, and a readable full-plan view.

**P1 (ship after P0 works):** weather-aware plan changes, missed-workout reconciliation, chat, personalities, plan history, and settings polish.

**Nice-to-have:** PWA install polish, weekly-volume chart, broad import edge-case support, and background scheduling. Do not let these delay the P0 flow.

The demo must work from seed data even when a third-party service is unavailable. Include sample screenshots, an idempotent seed command, and a visible error state with a retry action for AI or weather failures.

---

## 1. Product summary

**One-liner:** Show your coach your past runs, set your race, and it builds a plan that adapts, with a live prediction of your finish time.

**Primary user story:** A runner training for a half marathon (e.g., 21K on Sept 26) uploads screenshots of past runs from any app (Strava, Nike Run Club, watch summary screens). GPT-5.6 vision extracts structured run data. The coach agent generates a week-by-week plan toward the race, predicts the finish time with a confidence level, and re-plans whenever the user logs a run, misses one, reports fatigue, or the weather forecast changes. Every plan change comes with a short coach note explaining why.

**Core loop:**
```
event (run logged / screenshot uploaded / missed day / user opens app / user asks coach)
  → agent reads state (history, plan, goal, days remaining)
  → agent fetches weather forecast (tool)
  → agent assesses fitness, fatigue, adherence
  → agent updates plan + prediction (tools, structured output)
  → agent writes a coach note explaining the change
```

**Explicitly out of scope (mention as roadmap in README, do not build):**
Strava/Garmin OAuth, social features / goal matching, GPS run tracking, push notifications, native mobile apps, payment/premium anything.

---

## 2. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic v2 | Uvicorn server |
| DB | SQLite (file-based) | Hackathon-grade; single `pacecoach.db`. Alembic optional, plain `create_all` is fine |
| AI | OpenAI API, model `gpt-5.6` | Tool calling + vision + structured outputs. Check current API docs at build time for exact parameter names; do not rely on memory |
| Weather | Open-Meteo API | Free, no API key. Geocode once for user city, store lat/lon |
| Frontend | React 18 + Vite + Tailwind CSS | SPA, react-router. No component library required; Tailwind only |
| Serving | FastAPI serves `dist/` statically in production; Vite dev server proxies `/api` in dev | One deployable unit |
| Deploy | Railway or Render (free tier) | Single service, SQLite volume or accept ephemerality with seed script |
| Auth | Email + name, session cookie | See §4. No passwords |

Environment variables: `OPENAI_API_KEY`, `SECRET_KEY` (session signing), `APP_ENV`.

Repo layout:
```
/backend
  /app
    main.py            # FastAPI app, static serving, router mounting
    config.py          # env/settings via pydantic-settings
    db.py              # engine, session, Base
    models.py          # SQLAlchemy models
    schemas.py         # Pydantic request/response schemas
    auth.py            # session cookie auth
    /routers
      auth.py, goals.py, runs.py, imports.py, plan.py, coach.py, users.py
    /agent
      loop.py          # agent orchestration
      tools.py         # tool definitions + implementations
      prompts.py       # system prompts, personality blocks
      vision.py        # screenshot extraction
      weather.py       # Open-Meteo client
      prediction.py    # helpers for prediction validation
  seed.py              # demo data seeder (judge account)
  requirements.txt
/frontend
  (Vite React app)
README.md
```

---

## 3. Data models

All timestamps UTC in DB; display in user's timezone (default `Asia/Kolkata`, stored per user). Distances in kilometers, paces stored as seconds per km (integers), durations as seconds.

### User
- `id` (int, pk)
- `email` (str, unique, lowercase)
- `name` (str)
- `city` (str, default "Bengaluru")
- `lat`, `lon` (float, geocoded from city at signup via Open-Meteo geocoding API)
- `timezone` (str, default "Asia/Kolkata")
- `coach_personality` (enum: `steady` | `hype` | `drill` | `data`, default `steady`)
- `created_at`

### Goal
One active goal per user (enforce in API, not DB).
- `id`, `user_id` (fk)
- `race_name` (str, e.g., "Bengaluru Half")
- `distance_km` (float, e.g., 21.1)
- `race_date` (date)
- `target_time_seconds` (int, nullable — user may have no target; coach predicts regardless)
- `status` (enum: `active` | `completed` | `abandoned`)
- `created_at`

### Run
- `id`, `user_id`, `goal_id` (fk, nullable — runs can predate the goal)
- `date` (date)
- `distance_km` (float)
- `duration_seconds` (int)
- `avg_pace_sec_per_km` (int, derived, stored for query convenience)
- `effort` (enum nullable: `easy` | `moderate` | `hard`)
- `feel` (enum nullable: `great` | `ok` | `tired` | `rough`) — user's subjective report
- `notes` (str nullable)
- `source` (enum: `manual` | `screenshot`)
- `import_id` (fk nullable → ScreenshotImport)
- `created_at`

### ScreenshotImport
- `id`, `user_id`
- `status` (enum: `processing` | `review` | `confirmed` | `failed`)
- `image_count` (int)
- `raw_extraction_json` (text) — full model output for debugging
- `created_at`

Uploaded images: store under `/data/uploads/{user_id}/{import_id}/` on disk. Do not store in DB.

### Plan
One active plan per goal; re-planning creates a new version rather than mutating (cheap history, great for demo: "watch the plan evolve").
- `id`, `goal_id`, `user_id`
- `version` (int, increments per re-plan)
- `status` (enum: `active` | `superseded`)
- `rationale` (text) — coach's short explanation of this version
- `created_by_event` (str) — what triggered it: `initial` | `run_logged` | `missed_run` | `weather` | `user_request` | `checkin`
- `created_at`

### PlannedWorkout
- `id`, `plan_id`
- `date` (date)
- `workout_type` (enum: `easy` | `tempo` | `intervals` | `long` | `rest` | `cross`)
- `distance_km` (float nullable — null for rest/cross)
- `description` (str, e.g., "6k easy, conversational pace, ~6:10/km")
- `target_pace_sec_per_km` (int nullable)
- `status` (enum: `upcoming` | `completed` | `missed` | `skipped`) — linked loosely: agent marks completed/missed during assessment by matching logged runs to planned dates (same date ± tolerance)
- `matched_run_id` (fk nullable)

### Prediction
Append-only; the chart of predictions over time is a headline UI element.
- `id`, `goal_id`, `user_id`, `plan_id` (fk nullable)
- `predicted_time_seconds` (int)
- `confidence` (enum: `low` | `medium` | `high`)
- `top_factor` (str) — one sentence: the main thing moving the prediction
- `created_at`

### CoachNote
The coach's feed. Every agent action that changes anything produces one.
- `id`, `user_id`, `goal_id`
- `trigger` (str, same vocabulary as `created_by_event`)
- `message` (text) — written in the selected personality voice
- `created_at`

### ChatMessage
- `id`, `user_id`
- `role` (enum: `user` | `coach`)
- `content` (text)
- `created_at`

---

## 4. Auth

Deliberately minimal, judge-friendly:

- `POST /api/auth/login` with `{email, name}`. If email exists, log in (name ignored); else create user. Set a signed session cookie (`itsdangerous` or `starlette` SessionMiddleware, `SECRET_KEY`).
- `POST /api/auth/logout` clears cookie.
- `GET /api/auth/me` returns current user or 401.
- All other `/api/*` routes require the session; return 401 otherwise.
- README states plainly: hackathon-grade auth, no passwords by design, roadmap includes magic links.

Seed script creates `demo@pacecoach.app` with ~6 weeks of realistic run history, an active goal (21.1 km, Sept 26, 2026), an active plan, several predictions trending downward, and coach notes. Judges log in with that email and see a lived-in app immediately.

---

## 5. Agent architecture

### 5.1 Triggers

The agent (`run_coach_agent(user_id, trigger, context)`) fires on:

1. `run_logged` — after any manual run creation or confirmed screenshot import
2. `checkin` — user taps "Check in with coach" (also covers `missed_run`: agent detects planned workouts with past dates and no matching run during assessment)
3. `user_request` — a chat message that implies plan changes ("I'm traveling Thu–Sun", "my knee hurts")
4. `initial` — goal created (generates plan v1 + first prediction)

No background cron for the hackathon. Note cron as roadmap.

### 5.2 Loop

Standard tool-calling loop with GPT-5.6:

1. Build system prompt = base coach prompt + personality block + hard rules (see §5.4).
2. Build user message = trigger description + compact state snapshot (goal, days to race, last 14 days of runs, current plan week ± 1, latest prediction). Keep the snapshot small and structured (JSON); the agent uses tools for anything deeper.
3. Run the tool-calling loop (max 4 tool-call rounds for the MVP, then force a final answer) with the tools in §5.3. Begin with the smallest useful tool set: run history, current plan, prediction history, and weather. Add more tool calls only when they improve an observed result.
4. Final assistant message must conform to the `CoachTurnResult` structured output schema (§5.5). It contains a *proposed* plan and prediction; the server validates the complete result and persists all changes atomically. Always persist a CoachNote, and persist a ChatMessage if the trigger was chat.

Wrap the whole loop with a per-user in-process lock so two triggers can't re-plan concurrently.

### 5.3 Tools (function definitions given to the model)

| Tool | Args | Returns |
|---|---|---|
| `get_run_history` | `days_back: int` | list of runs (date, km, duration, pace, effort, feel, notes) |
| `get_current_plan` | — | active plan with all workouts and statuses |
| `get_weather_forecast` | `days_ahead: int (≤10)` | Open-Meteo daily forecast for user lat/lon: min/max temp, precipitation probability, plus 6–9 AM hourly temp/humidity (runners run mornings) |
| `get_prediction_history` | — | past predictions (time, confidence, date) |
| `propose_training_plan` | `workouts: [...]`, `rationale: str` | stages a proposed plan in the agent turn; it is not written until final-result validation succeeds |
| `propose_prediction` | `predicted_time_seconds`, `confidence`, `top_factor` | stages a proposed prediction; server sanity-checks (§5.6) before persistence |
| `mark_workout_status` | `workout_id`, `status`, `matched_run_id?` | reconcile plan vs reality |

Implement each as a plain Python function in `agent/tools.py`; a dispatcher maps tool-call names to functions and serializes results to JSON. Persist the validated plan version, prediction, and coach note in one database transaction, with an idempotency key per agent trigger. This avoids duplicate or partial plans after a retry or interrupted model call.

Vision extraction (§6) is a separate pipeline, not a tool in this loop.

### 5.4 System prompt: hard rules for the coach

Encode these as explicit rules in the base prompt (tune wording during build):

- Never increase weekly volume more than ~10% week over week.
- Always schedule at least one rest day per week; after a `hard` effort or a `rough`/`tired` feel, next day is easy or rest.
- Long run grows gradually and peaks ~2–3 weeks before race day; final 2 weeks taper.
- If forecast shows ≥32°C or high humidity at typical run time, shift long/hard sessions to cooler days or advise earlier starts, and say so in the note.
- If the user reports pain (not soreness), reduce load and advise seeing a professional; never coach through pain.
- Every plan change must come with a rationale a runner can understand in two sentences.
- Predictions must be grounded in actual paces and volume from the data, not optimism.
- Write all user-facing text in the selected personality voice (§7), but rules above override voice.

### 5.5 Structured output: `CoachTurnResult`

Final message must be JSON matching (use the API's structured-output mode):

```json
{
  "plan_changed": true,
  "prediction": {
    "predicted_time_seconds": 7620,
    "confidence": "medium",
    "top_factor": "Long-run pace improved 12s/km over three weeks"
  },
  "coach_note": "Moved your long run to Sunday — Saturday hits 33°C by 9am. Tomorrow is an easy 4k; your legs earned it after Tuesday's tempo.",
  "chat_reply": null
}
```

- `prediction` nullable (agent may decide nothing changed).
- `chat_reply` only when trigger was a chat message.
- If `plan_changed` is true, the turn must include a valid staged plan proposal; the server verifies and rejects inconsistent turns (retry once with an error message appended).

For the MVP, include the proposed workouts and rationale in the structured result (or retain the staged `propose_training_plan` payload) so that the server can validate and commit one coherent turn. The server, not the model tool call, owns the final database write.

### 5.6 Prediction discipline (server-side sanity checks)

Reject and retry (append validation error to conversation, one retry) if:
- predicted pace is >25% faster than the user's best recorded pace at ≥5k, or
- prediction is for a distance the user has never run more than 40% of and confidence is not `low`.

This keeps the agent honest and gives you a great line for the demo video ("the server fact-checks the coach").

Use a deterministic baseline estimate from recent comparable runs (for example, a standard distance-extrapolation formula) before any model adjustment. Show the result as an estimate, never a guarantee, and keep the model adjustment within a documented bounded range. This makes the prediction explainable even when training history is sparse.

---

## 6. Screenshot import pipeline (the wow feature)

Flow:

1. `POST /api/imports` — multipart, 1–5 images for the MVP (jpeg/png/webp, ≤10 MB each). Resize/compress uploads before the model call and cap the total request size. Create ScreenshotImport (`processing`), save files, return import id. Process synchronously in the request for the hackathon (FastAPI + `async`; acceptable at this scale) but keep the status field so a background version is a drop-in later.
2. Vision call to GPT-5.6: all images in one request, prompt: "These are screenshots of running-app activity summaries (Strava, Nike Run Club, Garmin, watch faces, etc.). Extract every distinct run." Structured output schema:

```json
{
  "runs": [
    {
      "date": "2026-06-28",
      "date_confidence": "exact | inferred | unknown",
      "distance_km": 6.02,
      "duration_seconds": 2131,
      "avg_pace_sec_per_km": 354,
      "source_app_guess": "Strava",
      "warnings": ["date inferred from 'Saturday' relative to screenshot metadata"]
    }
  ],
  "unreadable_images": [2]
}
```

Rules in the prompt: never invent values; use `null` and a warning when a field is unreadable; if only pace + distance are visible, compute duration; screenshots may contain multiple runs (list views) — extract each; dates like "Yesterday" or "Saturday" are `inferred` (assume screenshot taken on upload date unless the image shows a date).

3. Set status `review`; return extracted runs to the frontend.
4. **Review screen** (frontend): editable table of extracted runs. Rows with `unknown` dates or warnings highlighted; user fixes or deletes rows, then confirms.
5. `POST /api/imports/{id}/confirm` with the (possibly edited) rows → creates Run records (`source=screenshot`), dedupes against existing runs (same date + distance within 0.2 km ⇒ skip, report skipped), sets `confirmed`, then fires the agent with trigger `run_logged`.

Never write extraction output straight to Runs without the review step. This is both a data-quality decision and a demo beat (human-in-the-loop).

---

## 7. Coach personalities

`coach_personality` selects a voice block appended to the system prompt. Voice affects tone of coach notes and chat only; training logic and hard rules are identical across all four.

| Key | Name | Voice sketch |
|---|---|---|
| `steady` | Steady Sam | Calm, warm, experienced club coach. Short sentences. Default. |
| `hype` | Hype Coach | High energy, celebrates everything, emoji allowed, still gives real instructions |
| `drill` | The Sarge | Blunt, no coddling, dry humor. Never insulting about the user's body or health; pushes on discipline only |
| `data` | The Analyst | Talks in numbers: paces, percentages, trends. Minimal pep, maximum evidence |

Each block is ~120 words with 2 example lines. Personality switchable anytime in settings; takes effect next agent turn. In the demo video, switching personality and re-asking the same question is a 15-second segment that lands well.

---

## 8. API surface

All under `/api`, JSON, session-cookie auth except login.

```
POST   /auth/login                {email, name}
POST   /auth/logout
GET    /auth/me

GET    /users/me                  full profile
PATCH  /users/me                  {name?, city?, coach_personality?, timezone?}
                                  (city change re-geocodes)

POST   /goals                     {race_name, distance_km, race_date, target_time_seconds?}
                                  → creates goal, fires agent (initial): plan v1 + prediction
GET    /goals/active              goal + days_remaining + latest prediction
PATCH  /goals/{id}                edit; material changes (date/distance) fire agent (user_request)

GET    /runs?days_back=90
POST   /runs                      manual log {date, distance_km, duration_seconds, effort?, feel?, notes?}
                                  → fires agent (run_logged)
PATCH  /runs/{id}
DELETE /runs/{id}

POST   /imports                   multipart images → extraction → {import_id, extracted_runs, warnings}
POST   /imports/{id}/confirm      {runs: [...]} → creates runs, fires agent

GET    /plan/active               plan + workouts + statuses + rationale + version
GET    /plan/history              versions with rationales (the "plan evolution" view)

GET    /predictions               history for the trend chart
GET    /coach/notes?limit=20      feed
POST   /coach/checkin             fires agent (checkin) → returns resulting note (+ plan/prediction changes)
POST   /coach/chat                {message} → agent (user_request) → {chat_reply, plan_changed, ...}
GET    /coach/chat?limit=50       history
```

Agent-firing endpoints return the `CoachTurnResult` summary alongside the created resource, so the frontend can show "coach updated your plan" immediately without polling.

---

## 9. Frontend

### 9.1 Functional spec (build this)

SPA, seven routes, mobile-first (assume 390 px wide first, scale up). PWA manifest + icon so it installs to a phone home screen; skip service-worker offline logic.

**`/login`** — email + name, one button. On success → dashboard (or goal setup if no active goal).

**`/setup` (goal setup, also first-run wizard)** — three steps: (1) race name, distance (preset chips: 5K / 10K / 21.1K / 42.2K / custom), date, optional target time; (2) optional screenshot upload → extraction → review table (editable rows, warning highlights, delete row, confirm) — skippable; (3) pick coach personality (four cards with name + one sample line). Finish → agent builds plan v1 → dashboard.

**`/` (dashboard)** — the money screen:
- Hero: race name, distance, **countdown** (days, prominent), race date.
- **Prediction card**: predicted finish time (large), confidence badge, top factor line, and a small sparkline of prediction history (trend down = improving).
- **This week**: horizontal strip of the current week's workouts (day, type, distance, status: upcoming / done ✓ / missed). Tapping a workout shows its description + target pace.
- **Latest coach note** (with trigger label and time).
- Primary actions: "Log run", "Upload screenshots", "Check in with coach".

**`/log`** — quick-entry form: date (defaults today), distance, duration (mm:ss input mask), effort chips, feel chips, notes. Submit → show returned coach note as a toast/card ("Coach responded: …").

**`/plan`** — full plan: weeks as sections, workouts as rows; current version rationale at top; link to "Plan history" showing versions with rationale + trigger + timestamp (a vertical timeline is fine).

**`/coach`** — chat with the coach (history + input). When a chat turn changed the plan, render an inline system chip in the thread: "Plan updated to v7 — view". Coach notes feed accessible from a tab here.

**`/settings`** — name, city, timezone, personality selector, logout.

Charts: predictions sparkline/line and weekly volume bars. Use `recharts` or hand-rolled SVG, whichever Codex produces cleanly; no heavy charting frameworks.

Global behavior: while an agent call is in flight after log/upload/chat, show a "Coach is thinking…" state (these calls take seconds); optimistic UI not required. Errors surface as dismissible toasts.

### 9.2 Visual design — TO BE DECIDED (placeholder)

> **[VISHAL FILLS THIS IN LATER — Codex: until then, implement with the interim defaults below and keep all styling in Tailwind so a re-skin is cheap]**
>
> Decisions parked here:
> - Color palette / dark vs light (or both)
> - Typography
> - Logo / app name final
> - Overall vibe (sporty? minimal? playful?)
> - Any illustration/iconography style
>
> **Interim defaults for development:** dark theme, near-black background, one accent color (electric green `#22c55e` family) for progress/CTAs, Inter font, rounded-2xl cards, generous spacing, `lucide-react` icons. Semantic Tailwind usage (consistent spacing scale, no arbitrary values unless needed) so the later re-skin is a token swap, not a rewrite.

---

## 10. Weather integration

Open-Meteo, no key:
- Geocoding: `https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1` at signup / city change; store lat/lon.
- Forecast: `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&hourly=temperature_2m,relative_humidity_2m&forecast_days={n}&timezone={tz}`.
- Client in `agent/weather.py` with a 30-minute in-process cache (dict + timestamp). Trim hourly data to 5–10 AM before returning to the agent to keep tokens down.
- Use short HTTP timeouts and graceful fallback: a failed forecast must not block run logging, goal creation, or plan generation. Tell the coach that weather data is unavailable rather than inventing it.

---

## 10.1 Safety and privacy boundaries

- Present training plans and finish-time predictions as general guidance and estimates, not medical advice or guarantees.
- If a user reports pain (as distinct from normal soreness), reduce or pause training in the plan and advise evaluation by a qualified health professional. Do not diagnose injuries or encourage training through pain.
- Uploaded screenshots may contain personal activity data. Store them only for the import workflow, document the retention policy, and keep uploads and SQLite data on a persistent deployment volume. Do not assume ephemeral service storage will retain the demo account or imports.

---

## 11. Seed data (`seed.py`)

Creates the judge/demo account:
- User `demo@pacecoach.app`, name "Demo Runner", Bengaluru, personality `steady`.
- Goal: "Bengaluru Half Marathon", 21.1 km, 2026-09-26.
- ~26 runs over the past 6 weeks: 4–5 runs/week, distances 4–14 km, paces improving from ~6:20/km toward ~5:45/km, realistic variation, a couple of `tired` feels and one missed week (travel) for the agent to have talked about.
- 3–4 plan versions with rationales (initial, one weather shuffle, one missed-run adjustment).
- 5–6 predictions trending from ~2:22 to ~2:11, mixed confidence.
- Coach notes matching the plan versions.

Also seed Vishal's own account skeleton (email only) so real data lives separately from demo data.

`python seed.py` idempotent (wipe + recreate demo user's data only).

---

## 12. Build order (8 days)

| Day | Deliverable |
|---|---|
| 1 | Repo scaffold (backend + frontend skeletons), models, auth, runs/goals CRUD, seed script v0. **Start the primary Codex session here.** |
| 2 | Vision extraction pipeline end-to-end (upload → extract → review payload → confirm → runs). Test with real screenshots from your phone. Riskiest piece, done first. |
| 3 | Agent loop: tools, prompts, structured output, plan generation, prediction + sanity checks. CLI-triggerable for testing before UI exists. |
| 4 | Frontend: login, setup wizard (incl. import review), dashboard with countdown + prediction card + week strip. |
| 5 | Frontend: log flow, plan + history, coach chat, settings, personalities wired through. |
| 6 | Adaptive behaviors polish (missed-run detection, weather shuffles, checkin), deploy to Railway/Render, seed on deploy, bug pass on phone. |
| 7 | Demo video (script: cold open on dashboard → screenshot import wow → log a run, coach reacts → weather re-plan → personality switch → Codex workflow segment), README, `/feedback` session ID, repo cleanup, submit. |
| 8 | Buffer. Something always slips. |

Throughout: commit messages and a `docs/codex-notes.md` capturing where Codex accelerated work and where you made key decisions — this feeds the README section judges are told to look for.

---

## 13. README must include

- What it is, one paragraph + screenshot/GIF.
- Live URL + demo login (`demo@pacecoach.app`).
- Local setup: clone → env vars → `pip install` / `npm install` → `python seed.py` → run. Sample screenshots for testing the import feature included in `/sample-data`.
- **How Codex was used** (with the session ID) and **how GPT-5.6 is used at runtime** (agent loop, tools, vision, structured outputs) — with pointers to the exact files.
- Architecture sketch (the core loop diagram from §1 is enough).
- Roadmap: Strava OAuth, background daily agent, magic-link auth, social goal matching, GPS tracking.

---

## 14. Open questions parked for Vishal

1. Final app name (PaceCoach is a placeholder).
2. Visual design decisions (§9.2).
3. Whether to keep target-time input at goal creation or let the coach set it after first prediction (spec currently: optional input).
4. Demo video: screen-record on phone, laptop, or both.
