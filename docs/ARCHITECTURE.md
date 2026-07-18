# PaceCoach Architecture

Last updated: **2026-07-18**

PaceCoach is a FastAPI + React application for runners who want an adaptive
race plan, a grounded finish-time estimate, and a simple way to train with a
group. The server owns all training decisions and data changes; the browser is
an authenticated presentation layer.

## System shape

```mermaid
flowchart LR
  Runner[Runner browser]
  UI[React/Vite SPA]
  API[FastAPI routers]
  DB[(SQLite)]
  Files[Upload files]
  Agent[Coach agent]
  Model[GPT-5.6-luna]
  Weather[Open-Meteo]

  Runner --> UI
  UI -->|cookie-authenticated /api calls| API
  API <--> DB
  API <--> Files
  API --> Agent
  Agent -->|when API key is configured| Model
  Agent --> Weather
  Agent -->|one validated transaction| DB
```

## Design principles

- **Server is authoritative.** The frontend never calculates training plans,
  grants access, or writes derived training state itself.
- **Useful without the model.** If the OpenAI key is absent or a model turn
  fails, a deterministic planner still creates a safe plan, estimate, and
  coach note.
- **Safety before motivation.** Pain pauses training and creates a rest-only
  plan until the runner reports that pain has cleared.
- **Private by default.** A runner sees their own data; group data is visible
  only to group members; admin data requires a separate elevated session.
- **Version rather than overwrite.** Each coach turn creates a new plan and
  prediction record, preserving why training changed over time.

## Frontend

`frontend/src/main.jsx` is a small hash-router shell. It restores the user
session, loads the active goal/plan/predictions/notes, and keeps normal runner
routes behind the goal/plan gate. `#/groups`, `#/settings`, and the hidden
`#/admin` route can be reached before a goal exists.

| Area | Files | Design and responsibility |
|---|---|---|
| API client | `frontend/src/api.js` | One `fetch` wrapper adds the JSON header, sends session cookies, normalizes errors, and exposes one helper per API action. |
| Formatting/UI atoms | `format.js`, `components/ui.jsx` | Shared duration/date/pace helpers plus small presentation pieces such as the logo, toast, and loading state. |
| Runner pages | `pages/Login.jsx`, `Setup.jsx`, `Dashboard.jsx`, `PlanPage.jsx`, `HistoryPage.jsx`, `CoachPage.jsx`, `SettingsPage.jsx` | Login and first-goal setup; current plan/dashboard; full plan/history; run-history charts/delete; coach chat; profile/session/account deletion. |
| Group page | `pages/GroupsPage.jsx` | Create/join groups, choose a group, show the relay-style leaderboard, and expose invite rotation only to the leader. |
| Admin page | `pages/AdminPage.jsx` | Hidden route that first unlocks elevated access, then shows aggregated runner activity and a selected runner's training record. It does not show chat or uploaded images. |
| Visual system | `styles.css` | One responsive black/carbon, warm-white, ember-orange design system using Sora. The distinctive group relay board and admin control-room views stay within that system. |

## Backend foundation

| Component | Files | Responsibility |
|---|---|---|
| App assembly | `backend/app/main.py` | Creates tables at startup, adds sessions/CORS, mounts routers, and serves built frontend assets in production. |
| Configuration | `config.py`, `db.py` | Loads `backend/.env`, anchors the default SQLite path to `backend/`, and creates the SQLAlchemy engine/session factory. Default runtime model is `gpt-5.6-luna`. |
| Data model | `models.py`, `schemas.py` | SQLAlchemy tables plus validated API request/response models. Timestamps are stored as naive UTC; calendar decisions use a runner's configured timezone where relevant. |
| Shared authorization | `deps.py` | Resolves the signed-in user and active goal, formats API output, and enforces short-lived elevated admin sessions. |
| Feature routers | `routers/*.py` | Each resource owns its own HTTP contract and database work: auth, users, goals, runs, imports, plan, predictions, coach, groups, and admin. |

### Core data ownership

- `User` owns goals, runs, plans, predictions, coach notes, chat messages, and
  screenshot imports.
- `Goal` has versioned `Plan` records. A plan has dated `PlannedWorkout`
  records; a workout can reference the `Run` that completed it.
- `Prediction` and `CoachNote` are append-only coaching history linked to a
  goal and user.
- `ScreenshotImport` tracks review state; image files are stored under
  `data/uploads/<user id>/<import id>/`, not in SQLite.
- `RunnerGroup` has one `leader_id`; `GroupMembership` makes membership and
  leader hand-offs explicit and prevents duplicate memberships.

## Coach and import pipeline

### Coaching turn

`backend/app/agent/loop.py` is the orchestration boundary.

1. It takes a per-user in-process lock and reconciles prior workouts against
   logged runs.
2. It checks for pain. A pain report bypasses GPT and creates a rest-only plan.
3. With `OPENAI_API_KEY` configured, it calls GPT-5.6-luna through a bounded
   Responses API tool loop (maximum four tool rounds).
4. The model can read run history, current plan, weather, and prediction
   history. It returns a structured `CoachTurnResult`; it does not write to the
   database directly.
5. `validation.py` validates plan structure, rest days, weekly volume growth,
   and prediction realism. One corrected retry is allowed.
6. If the model path is unavailable or invalid, `planner.py` supplies a
   deterministic Riegel-based prediction and conservative workout template.
7. The final plan version, prediction, coach note, and optional chat messages
   are persisted together.

Supporting modules:

| Module | Purpose |
|---|---|
| `planner.py` | Runner-local dates, run/workout matching, deterministic plans and predictions, pain pause. |
| `prompts.py` | Coaching rules and the four presentation personalities. |
| `tools.py` | Read-only model tool definitions and dispatch. |
| `validation.py` | Server-side guardrails for model proposals. |
| `vision.py` | Image preprocessing and structured screenshot run extraction. |
| `weather.py` | Cached, short-timeout Open-Meteo geocoding/forecast client. |
| `turn.py` | Typed draft and persisted-turn objects shared by the agent modules. |

### Goal, run, and import flows

```text
Create goal
  → save the new active goal and first coach turn atomically
  → if planning fails, roll back instead of leaving a plan-less active goal

Log or confirm imported run
  → save run(s)
  → reconcile workouts and run one coach turn
  → save a new plan version, prediction, and note

Delete run
  → clear linked planned-workout references
  → restore workout state where needed
  → replan once for the active goal

Upload screenshots
  → validate/store images → vision extraction → editable browser review
  → confirm deduplicated runs → coaching turn
```

The recovery endpoint `POST /api/goals/active/rebuild-plan` repairs legacy
active goals that have no plan without replacing a valid plan.

## Groups, administration, and account deletion

### Groups

`routers/groups.py` is an authenticated private group boundary.

- A creator becomes the leader and receives a random invite code.
- Joining requires that code; a member can view the shared board but cannot
  read or rotate the code.
- The board reports weekly distance, seven-day run count, 30-day distance,
  active-goal context, and latest prediction for members.
- A leader may rotate the invite. When a leader leaves or deletes their
  account, the earliest remaining member becomes leader; an empty group is
  removed.

### Admin

`#/admin` is hidden only for convenience. Real enforcement lives in
`deps.admin_user` and `routers/admin.py`:

1. The signed-in email must appear in `ADMIN_EMAILS`.
2. The user submits both `ADMIN_PASSWORD` and `ADMIN_ACCESS_KEY`.
3. The server stores a short-lived elevated session tied to that user.
4. Every overview/detail request validates the allowlist and expiry again.

The admin view is operational: runner profile, goals, runs, plan versions,
predictions, and group membership. It deliberately omits private chat content
and source images.

### Account deletion

`DELETE /api/users/me` requires the runner to type their email. The server
deletes private coaching records in foreign-key-safe order, transfers group
leadership when possible, clears the session, and removes only that user's
upload directory after the database transaction succeeds.

## Operational boundaries and limitations

- `backend/seed.py` deterministically rebuilds only `demo@pacecoach.local`.
  `backend/seed_sample_community.py` deterministically rebuilds only five
  `@pacecoach.sample` test accounts and its two named sample groups, so it can
  be rerun for local Admin/Groups testing without changing real runner data.
- Authentication is intentionally passwordless for the MVP. It is not a
  substitute for verified email, rate limiting, CSRF controls, or a full
  production identity system.
- SQLite and `Base.metadata.create_all()` suit the MVP but do not provide
  schema migrations. Back up production data before schema changes.
- Per-user coach locks are in-process. A multi-instance deployment would need
  distributed coordination/idempotency.
- GPT requests have an explicit 30-second timeout and no automatic SDK retry;
  the deterministic fallback keeps a runner action responsive.
- Model and vision calls run synchronously in request handling. A slow coach
  turn can hold a SQLite transaction; vision reports a controlled failure but
  has no deterministic extraction fallback.
- Admin configuration is disabled until all `ADMIN_*` values are set on the
  server. Never put those values in frontend code or Git.
- Screenshot files and extraction records remain until account deletion; no
  retention/expiry job exists yet.
- The frontend has no automated test suite. Its custom hash router and
  plan-recovery view currently depend on API error text, so backend wording is
  part of that temporary integration contract.
- Most runner-facing calendar logic uses the runner timezone, but a few
  secondary summaries still use server-local dates and should be normalized
  before a multi-region deployment.
- Docker/Render configuration exists, but a deployed HTTPS smoke test and
  persistent-volume verification remain required.

## Related documentation

- [Current task state](../tasks/state.md) — dated status, verification, and
  next work.
- [Documentation instructions](INSTRUCTIONS.md) — what to update after a
  change and the standing project constraints.
- [README](../README.md) — public overview, setup, and deployment notes.
