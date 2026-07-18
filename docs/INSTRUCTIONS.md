# PaceCoach Documentation Instructions

Last updated: **2026-07-18**

This repository keeps only four active Markdown documents. Do not create a
new session note, duplicate a spec, or paste a long changelog into several
places. Git history is the archive.

| Document | Audience | Keep it current when… |
|---|---|---|
| `README.md` | Users, reviewers, deployers | Product behavior, setup, public demo/deployment details, or environment requirements change. |
| `tasks/state.md` | The next development session | Any meaningful work finishes, priorities change, a blocker appears, or verification is run. |
| `docs/ARCHITECTURE.md` | Developers | A durable component, data flow, security boundary, integration, or operational limitation changes. |
| `docs/INSTRUCTIONS.md` | Contributors | The documentation process, standing preferences, constraints, or quality bar changes. |

## Required update routine

After a feature, bug fix, or major investigation:

1. Run `git status --short` and `git log --oneline -10`.
2. Update `tasks/state.md` with today's date, what changed, what remains,
   blockers/risks, verified commands, branch/commit state, and configuration
   that still needs a human decision.
3. Update `docs/ARCHITECTURE.md` only when the change affects a lasting
   component, route, data model, trust boundary, or deployment behavior.
4. Update `README.md` only if a runner or deployer needs to know the change.
5. Keep summaries factual and short. Link to source files or Git commits
   rather than restating the same design in several documents.

Before ending a session, ensure `tasks/state.md` answers these questions:

- What is working now, and on what date was it verified?
- What is the next concrete action, in priority order?
- What is blocked by a user choice, secret, deployment, or external service?
- Which files/areas changed and which commands passed?
- Is the worktree clean, staged, committed, or intentionally dirty?

## What belongs where

| Change | Update |
|---|---|
| A new page, API router, model, or background/data flow | `tasks/state.md` + `docs/ARCHITECTURE.md`; add README only if user-facing. |
| A one-off bug fix or test | `tasks/state.md`; architecture only if it reveals a permanent rule/boundary. |
| Environment variable or start/build/deploy change | `tasks/state.md`, `README.md`, and Architecture if it changes operational design. |
| UI appearance or interaction change | `tasks/state.md`; record a durable visual decision in this file if it becomes a standing preference. |
| Security/privacy change | All relevant documents: state, Architecture, and README if users need to configure or understand it. |
| Completed task | Remove it from active next steps; keep only a dated one-line milestone in state. |

## Standing user and product preferences

- Keep the interface **premium athletic**: near-black/carbon surfaces,
  warm-white text, restrained ember-orange accents, readable Sora typography,
  and no copied third-party sports branding.
- Prefer a small number of intentional, mobile-readable views over generic
  dashboards. Group training should feel like a club relay board; admin should
  feel like a compact control room.
- Keep the runner experience direct and calm. Safety guidance must be clear,
  not dramatic or diagnostic.
- Use `gpt-5.6-luna` as the configured model. Tests should mock model calls so
  ordinary regression checks do not spend money.
- Protect sensitive capabilities on the server. A hidden URL is never a
  security mechanism; admin access needs allowlist + password + access key,
  and group data must remain group-scoped.
- Keep project notes clean, dated, and non-repetitive. Do not recreate the
  retired `session-*`, `PROJECT.md`, or `pacecoach-spec.md` documents.

## Engineering constraints and risk areas

| Area | Constraint / difficulty | Working rule |
|---|---|---|
| Coach reliability | Model calls can be slow, fail, or return invalid plans. | Preserve bounded timeouts, validation, atomic persistence, and deterministic fallback. |
| Safety | Training advice is not medical care. | Pain creates a rest-only plan and recommends professional evaluation; do not weaken this path without explicit review. |
| Data integrity | Plans, runs, predictions, and workout links are related. | Preserve transactional writes; deletion must clear or repair dependent references first. |
| Privacy | Runs, screenshots, chat, groups, and admin data have different audiences. | Keep route-level authorization, minimize admin detail, and never expose server secrets to the client. |
| Database evolution | SQLite `create_all()` has no migrations. | Back up data and plan a migration before changing production schema. |
| Deployment | Local SQLite/files need a persistent mount. | Verify database and upload persistence on the real host before calling a deployment complete. |
| Existing worktree | The user may have unrelated or uncommitted files. | Inspect before editing, preserve unrelated work, and never reset/clean broadly. |

## Documentation quality rules

- Date rolling status entries as `YYYY-MM-DD`.
- Use an explicit **verified** result only after running the named command or
  live check.
- Never copy `.env` secrets, access keys, tokens, cookies, or personal data
  into Markdown.
- Describe current behavior, not planned behavior, in Architecture.
- Put plans and priorities in `tasks/state.md`; put implementation design in
  Architecture; put setup in README.
- When replacing stale documentation, consolidate its useful durable decision
  once, then delete the duplicate rather than leaving competing sources of
  truth.
