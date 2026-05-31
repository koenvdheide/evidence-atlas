# Evidence Atlas

The Evidence Atlas is an MVP for loading a small, fixture-backed biomedical evidence dataset into a FastAPI backend and browsing it in a Vite React frontend.

## Safety Boundary

This repository does not provide medical advice, dosing guidance, synthesis instructions, procurement advice, compound optimization guidance, self-experimentation guidance, or therapeutic recommendations.

Evidence labels are triage aids for source review, not efficacy or safety predictions. They describe how a source record or curated claim is categorized in this project.

## Local Setup

Prerequisites:

- Python 3.14
- Node.js 24 LTS with npm

Install the Python package and frontend dependencies from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
cd frontend
npm install
cd ..
```

## Bundled Snapshot

The MVP uses this pinned bundled snapshot run ID:

```text
2026-05-22T153000Z
```

Promote the bundled fixtures into a generated snapshot:

```powershell
python -m atlas ingest --source all --run-id 2026-05-22T153000Z
```

Load that snapshot into the local SQLite atlas database:

```powershell
python -m atlas load --snapshot-run 2026-05-22T153000Z
```

Run the backend API:

```powershell
uvicorn atlas.api:app --host 127.0.0.1 --port 8000
```

Run the frontend in another shell:

```powershell
cd frontend
$env:VITE_API_BASE_URL = "http://localhost:8000"
npm run dev
```

For persistent local frontend configuration, copy `frontend/.env.example` to `frontend/.env.local` and edit that file. Local `.env` files are ignored by Git.

## Docker Compose

Docker Compose can ingest the bundled fixtures, load SQLite, start the backend, and start the frontend:

```powershell
docker compose up --build
```

Set `SNAPSHOT_RUN_ID` to create or refresh a fixture-backed snapshot for that run ID before loading it:

```powershell
$env:SNAPSHOT_RUN_ID = "2026-05-22T153000Z"
docker compose up --build
```

## Tests

Run the Python checks from the repository root:

```powershell
python -m ruff check .
python -m mypy atlas
python -m pytest
```

Run the frontend checks from `frontend`:

```powershell
npm ci --no-audit
npm test
npm run build
```

## Screenshots

Screenshots for releases or review notes belong in `docs/screenshots/`. The directory is tracked with `.gitkeep` so it exists before the first screenshot is added.
