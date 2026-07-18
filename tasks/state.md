# PaceCoach — Current Task State

Last updated: **2026-07-18**

This is the single dated handoff for active work. Read
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) for design details and
[`docs/INSTRUCTIONS.md`](../docs/INSTRUCTIONS.md) before changing the project.

## Current status

| Area | Status | Evidence / note |
|---|---|---|
| Core runner flow | Working locally | Login → goal → adaptive plan/prediction → run/import/check-in/chat → versioned replan. |
| Screenshot import | Working flow | Upload → GPT extraction → editable review → deduplicated confirmation → optional replan. A live vision smoke test remains useful before release. |
| Coaching | Working with fallback | Runtime model is `gpt-5.6-luna`; deterministic planning keeps the app usable when the key/model path fails. A live plan-recovery call succeeded on 2026-07-18. |
| Safety | Working | Pain creates a persistent rest-only plan until the runner reports clearance. |
| Plan/history | Working | Full plan/history, run-history charts, delete-with-replan, and goal-plan recovery are present. |
| Groups | Working locally | Private group creation/joining, shared progress stats, leader-only invite rotation, and leadership hand-off are implemented. `seed_sample_community.py` adds a reproducible test community. |
| Admin | Working locally | Hidden `#/admin` is server-protected by allowlist + password + access key + expiring elevated session. The requested administrator's unlock and overview APIs were verified on 2026-07-18; no secrets are configured in tracked files. |
| Account controls | Working locally | Visible sign-out and typed-email account deletion; deletion removes private data/uploads and handles group leadership. |
| Automated checks | Passing | Backend: 21 passed (one third-party TestClient deprecation warning). Frontend: production build passed. |
| Deployment | Not yet verified | `Dockerfile` and `render.yaml` exist; no deployed URL or HTTPS/persistence smoke test yet. |

## Dated milestones

- **2026-07-15** — initial FastAPI/React runner loop and black/ember visual
  direction established.
- **2026-07-16** — agent package, screenshot review, plan/history, chat,
  weather/safety guardrails, and baseline tests were added.
- **2026-07-18** — resolved plan-less goal recovery and bounded AI calls;
  completed run history/delete consistency, charts, deployment files, groups,
  protected admin monitoring, account deletion, reproducible Admin/Groups
  sample data, and documentation cleanup. The implementation is captured in
  `d51abab`.

## Immediate next steps

1. **Rotate local admin credentials before any shared deployment.** The
   requested email is allowlisted locally and the unlock/overview flow passed.
   Keep the password and access key in the server environment only, then use
   deployment-specific values.
2. **Run release smoke tests.** Test a real screenshot import with the
   configured GPT model, then deploy with the persistent disk and verify HTTPS
   sessions, SQLite persistence, uploads, Groups, and Admin.
3. **Decide the release boundary.** Before merging or deploying, decide
   whether passwordless runner login is acceptable for a closed beta; otherwise
   add verified authentication, CSRF protection, and rate limits first.
4. **Finish release material.** Add any extra visual samples, set the live URL
   and Codex session reference in README, and record the demo video.
5. **Address production hardening if this becomes public.** Replace
   passwordless runner login, add rate limiting/CSRF protection, define upload
   retention, add migrations/backups, and use distributed coordination before
   running multiple app instances.

## Known constraints and risks

- Runner login is email + name only. It is intentionally demo-grade, not full
  identity verification.
- Admin access is disabled until server-side credentials are configured. Never
  copy them into Markdown, frontend code, or Git.
- SQLite and `Base.metadata.create_all()` have no migration path; back up data
  before schema changes in a real deployment.
- Coach locks and weather cache are process-local; the app is designed for one
  process/instance today.
- AI and vision calls are synchronous. Coaching has a 30-second bounded call
  and deterministic fallback; vision has no deterministic extraction fallback.
- Screenshot files remain until account deletion; no expiration policy exists.
- The frontend has no automated test suite yet, and its recovery UI currently
  recognizes specific backend error text.
- Some lower-priority summaries still use server-local dates; runner-facing
  plan/history/group calculations use the runner timezone.

## Verification

Run these from the repository root unless noted otherwise:

```bash
cd backend && ../.conda/bin/python -m pytest tests/ -q
cd frontend && npm run build
```

Last verified on 2026-07-18:

- Backend tests: **21 passed**, one external `TestClient` deprecation warning.
- Frontend build: **passed**.
- `git diff --check`: **passed** after this documentation consolidation.
- Sample-community seeder: **passed**; the configured administrator unlocked
  the Admin browser UI and saw 11 users and 3 groups in the local database,
  including complete seeded runner detail for Maya Shah.

## Repository state

- Branch: `codex/runner-community-admin`
- Last feature revision: `d51abab` — `feat: add groups, admin monitoring, and runner controls`
- Remote: `origin` → `https://github.com/vishalagar/RunningCoach.git`
- Worktree: clean at handoff; preserve any later untracked files until their
  scope is confirmed.
- Deployment: not live.

## Important files

| File / directory | Why it matters |
|---|---|
| `docs/ARCHITECTURE.md` | Durable component, data-flow, privacy, and operation design. |
| `docs/INSTRUCTIONS.md` | Rules for keeping docs concise and current. |
| `backend/app/agent/` | GPT/fallback coaching, safety, validation, weather, and vision. |
| `backend/app/routers/` | API boundaries, including `groups.py` and `admin.py`. |
| `backend/app/models.py` / `schemas.py` | Persistence model and API contract. |
| `frontend/src/main.jsx` / `api.js` | Hash routing/app state and all browser API calls. |
| `frontend/src/pages/` | Runner, Groups, Settings, and Admin interfaces. |
| `backend/.env.example` | Safe variable names and defaults; real values belong only in ignored `.env`. |
| `backend/seed_sample_community.py` | Idempotent local demo community for Admin and Groups testing. |
| `Dockerfile` / `render.yaml` | Production build and Render deployment starting point. |

## Start here next session

1. Read this file and `docs/ARCHITECTURE.md`.
2. Run `git status --short`; preserve unrelated changes.
3. Run the relevant verification command before changing behavior.
4. Update this file again when the next meaningful unit of work is complete.
