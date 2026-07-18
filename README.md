# PaceCoach

An AI running coach that reads screenshots of your past runs, builds an adaptive training plan for a target race, predicts your finish time, and re-plans when life (or Bengaluru weather) gets in the way.

Built for OpenAI Build Week 2026 (track: *Apps for your life*), with the majority of development done in Codex sessions.

**Live URL:** _to be added after deployment_
**Demo login:** `demo@pacecoach.app` (any name — the seeded judge account, no password by design)

## What it does

- **Screenshot import** — upload 1–5 screenshots from any running app (Strava, Nike Run Club, watch summaries); GPT-5.6-luna vision extracts every run into an editable review table. Nothing is written until you confirm — the human stays in the loop.
- **Adaptive plan** — a week-by-week plan toward your race. Every logged run, missed workout, check-in, or chat message can produce a new plan version with a coach note explaining why.
- **Finish-time prediction** — grounded in your actual paces, shown with a confidence level and the top factor moving it, trending on the dashboard.
- **Coach chat with four personalities** — Steady Sam, Hype Coach, The Sarge, The Analyst. Voice changes; the training rules don't.
- **Run history** — every run on the record, with removal (confirmed, and the coach re-reads history on the next turn).
- **Training groups** — runners can create or join private squads, compare weekly/30-day training progress, and let a group leader manage a rotating invite code.
- **Protected operations view** — `#/admin` is intentionally absent from normal navigation and requires an allowlisted login plus a server-side password and separate access key. It shows training metrics, not private chat or source images.
- **Safety first** — report pain (not soreness) and the coach pauses training with a rest-only week and advises seeing a professional. Predictions are estimates, never guarantees or medical advice.

## How GPT-5.6-luna is used at runtime

GPT-5.6-luna is the engine, not decoration:

| Use | Where |
|---|---|
| Tool-calling coach agent (max 4 tool rounds, structured `CoachTurnResult` output) | `backend/app/agent/loop.py` |
| The four read-only tools the model calls (run history, current plan, weather, prediction history) | `backend/app/agent/tools.py` |
| Hard coaching rules + personality voices in the system prompt | `backend/app/agent/prompts.py` |
| Vision extraction of run screenshots (structured output, never invents values) | `backend/app/agent/vision.py` |
| Server-side validation — "the server fact-checks the coach": rejects overconfident predictions, plans without rest days, >10% weekly volume jumps | `backend/app/agent/validation.py` |

A deterministic planner (`backend/app/agent/planner.py`, Riegel-formula baseline) is the graceful fallback when no `OPENAI_API_KEY` is configured or the model call fails — the demo never breaks.

## Run locally

Backend (Python 3.12):

```bash
cd backend
cp .env.example .env          # set OPENAI_API_KEY to enable the GPT paths
pip install -r requirements.txt
python seed.py                # idempotent; rebuilds only the demo account
uvicorn app.main:app --reload
```

Frontend (second terminal):

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` and log in as `demo@pacecoach.app`. To test the production single-service path instead: `npm run build` in `frontend/`, then open `http://127.0.0.1:8000` — FastAPI serves the built app.

Tests: `cd backend && python -m pytest tests/`

### Seed a dummy community for Groups and Admin

For local testing only, this creates five `@pacecoach.sample` runners with
recent runs, active goals, plans, predictions, and two private groups. It does
not modify real accounts:

```bash
cd backend
../.conda/bin/python seed_sample_community.py
```

### Configure the private admin view

Choose your own values in `backend/.env` (never commit them), then restart the backend:

```bash
ADMIN_EMAILS=you@example.com,another-admin@example.com
ADMIN_PASSWORD=your-long-unique-password
ADMIN_ACCESS_KEY=a-different-long-access-key
ADMIN_SESSION_TTL_HOURS=8
```

Sign in with an allowlisted email and navigate directly to `#/admin`. The route is hidden from the runner navigation, but the server also verifies the allowlist, password, access key, and an expiring elevated session before it returns any user metrics.

## Deploy

One Docker service (multi-stage build: Node builds the frontend, Python serves API + static files). `render.yaml` is a ready Render blueprint: persistent disk at `/app/data` for SQLite + uploads, `SECRET_KEY` generated, `OPENAI_API_KEY` set in the dashboard, `SEED_ON_START=1` rebuilds the demo account on boot (always via the deterministic planner — no API cost).

## Architecture

```
event (run logged / screenshots imported / missed day / check-in / chat)
  → agent reads state (history, plan, goal, days remaining)
  → agent calls tools (run history, plan, weather via Open-Meteo, predictions)
  → server validates the proposed plan + prediction (sanity checks, retry once)
  → one transaction: new plan version + prediction + coach note (+ chat reply)
```

Stack: FastAPI + SQLAlchemy + SQLite, React 18 + Vite SPA, session-cookie auth (hackathon-grade, passwordless by design), Open-Meteo for weather (no key needed).

For the code-level component and data-flow design, see
[Architecture](docs/ARCHITECTURE.md). The dated internal handoff and current
priorities live in [tasks/state.md](tasks/state.md).

## Built with Codex

_Codex `/feedback` session ID: to be added before submission._

## Sample data

`sample-data/` — includes `sample-run-summary.png`, a representative running
summary screenshot for exercising the editable import-review flow.

## Roadmap

Strava OAuth auto-sync (Apple Watch → Strava → PaceCoach webhooks), GPX/TCX file import, magic-link auth, background daily agent, social goal matching, GPS tracking.
