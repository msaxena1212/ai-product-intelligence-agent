# AI Product Intelligence Agent

Import product events from a CSV and see activity, activation, funnel, feature adoption and retention in a dashboard. It also points out problems, such as one platform activating fewer users, with the numbers behind each one. If your events have other names, choose them under "Event names" on the dashboard.

**Stack:** Next.js, FastAPI, SQLAlchemy, MariaDB. Status and plan: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## What it looks like

These screenshots use the invented demo data from `scripts/generate_demo_data.py`.

**Insights** point out problems and show the numbers behind them:

![Insights panel: new Android users activate less often, 27% against 65% on other platforms, and 46% of new users stop after “Signup completed”](docs/images/insights.png)

**Questions** are answered from calculated figures, with a comment from a local AI model:

![Question box comparing activation by platform: Web 65%, iOS 58%, Android 27%](docs/images/question.png)

**Metrics** cover activity, the conversion funnel, feature adoption and retention:

![Dashboard with headline numbers, a daily active users chart, the conversion funnel, feature adoption and a weekly retention table](docs/images/dashboard.png)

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

Open <http://localhost:3000> and sign in. The API documentation is at <http://localhost:8000/docs>.

## First-time install

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
cd ..\frontend
npm install
```

## Accounts

There is no public sign-up. With the database running, create an account from `backend/`; it asks for a password:

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.accounts add you@example.com
```

`password`, `remove` and `list` work the same way. Everyone with an account can see and change every product.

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

GitHub runs these tests, a migration check, and the frontend lint and build on every pull request and every push to `main`. See `.github/workflows/tests.yml`.
