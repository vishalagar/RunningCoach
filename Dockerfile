# Stage 1: build the React frontend.
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python runtime serving the API and the built frontend.
FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=frontend /build/dist frontend/dist

# /app/data holds the SQLite file and screenshot uploads; mount a persistent
# disk here in production (see render.yaml).
RUN mkdir -p /app/data

WORKDIR /app/backend
EXPOSE 8000
CMD ["sh", "-c", "if [ \"$SEED_ON_START\" = \"1\" ]; then python seed.py; fi && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
