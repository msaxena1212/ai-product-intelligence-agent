# AI Product Intelligence Agent

Import product events from a CSV and see activity, activation, funnel, feature adoption and retention in a dashboard. It also points out problems, such as one platform activating fewer users, with the numbers behind each one. If your events have other names, choose them under "Event names" on the Data page.

**Stack:** Next.js, FastAPI, SQLAlchemy, MariaDB. Status and plan: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## What it looks like

These screenshots use the invented demo data from `scripts/generate_demo_data.py`.

The **overview** shows activity and the problems worth a look:

![Overview page with a 3D chart of four weeks of daily users, six coloured cards of headline numbers, a daily active users chart and two findings: new Android users activate less often, and 46% of new users stop after “Signup completed”](docs/images/dashboard.png)

**Insights** show the numbers behind each problem and suggest what to try:

![Insights page: 27% of new Android users activate against 65% on other platforms, and 46% of new users stop after “Signup completed”](docs/images/insights.png)

**Funnel & retention** covers the conversion funnel, feature adoption and who comes back:

![Funnel and retention page with a conversion funnel, feature adoption bars and a weekly retention table](docs/images/funnel.png)

**Questions** are answered from calculated figures, with a comment from a local AI model:

![Question page comparing activation by platform: Web 65%, iOS 58%, Android 27%](docs/images/question.png)

## Run it

You need the database set up once: see [section 4 of the status document](docs/PROJECT_STATUS.md#4-moving-to-local-mariadb).

On Windows, double-click `start.cmd`. It starts both parts and opens the dashboard. To start them yourself instead, start the API from `backend/`:

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second terminal, start the dashboard from `frontend/`:

```powershell
npm run dev
```

Open <http://localhost:3000>. Anyone who can open it can look around; to make changes, sign in at <http://localhost:3000/#sign-in>. The API documentation is at <http://localhost:8000/docs>.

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

Visitors see every product and can ask questions, but only accounts can create, import, change or delete. **Don't import private data into a copy that others can open.** There is no public sign-up and no visible sign-in link: the owner goes to `/#sign-in`. With the database running, create an account from `backend/`; it asks for a password:

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.accounts add you@example.com
```

`password`, `remove` and `list` work the same way. Everyone with an account can change every product.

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
