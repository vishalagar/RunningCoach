# PaceCoach

PaceCoach turns a runner's recent activity into a practical race plan that adapts after each logged run. The current P0 build includes a seeded demo, passwordless session login, goal creation, logging, versioned plans, conservative finish-time estimates, coach notes, and an OpenAI-backed screenshot-review API.

## Run locally

Create and activate the project environment:

```bash
conda activate /Users/vishal/Desktop/Desktop/Codex_running_coach/.conda
```

Configure and seed the backend:

```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` and use `demo@pacecoach.app` with any name. The seed command is safe to rerun and resets only the demo runner's training data.

## Runtime AI

Set `OPENAI_API_KEY` to enable GPT-5.6 for coach explanations and screenshot extraction. Coach turns continue with a deterministic, conservative planning fallback when the API is unavailable; screenshot extraction intentionally fails clearly without a key so that no data is fabricated.

The import endpoint accepts up to five JPEG, PNG, or WebP screenshots, uses GPT-5.6 vision with structured output, and returns extracted rows for review. Only `POST /api/imports/{id}/confirm` writes reviewed rows to the running history.

## Current scope

The dashboard is deliberately focused on the P0 loop. Next work: the import-review screen, full plan history, coach chat, weather-aware adjustments, and deployment persistence.
