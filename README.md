# AI Product Intelligence Agent

Import product events from a CSV and see activity, activation, funnel, feature adoption and retention in a dashboard. It also points out problems, such as one platform activating fewer users, with the numbers behind each one.

**Stack:** Next.js, FastAPI, SQLAlchemy, MariaDB. Status and plan: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## Run it

You need the database set up once: see [section 4 of the status document](docs/PROJECT_STATUS.md#4-moving-to-local-mariadb).

Start the API from `backend/`:

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second terminal, start the dashboard from `frontend/`:

```powershell
npm run dev
```

Open <http://localhost:3000>. The API documentation is at <http://localhost:8000/docs>.

## First-time install

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
cd ..\frontend
npm install
```

## AI answers (optional)

The question box needs [Ollama](https://ollama.com/download) and a 2 GB model, both free. Your data stays on your computer.

```powershell
ollama pull llama3.2:3b
```

Then set `LLM_ENABLED=true` in `backend/.env` and restart the API.

## Tests

From `backend/`, with the database running:

```powershell
.venv\Scripts\python.exe -m pytest -q
```
