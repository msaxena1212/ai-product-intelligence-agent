# Project Status and Completion Plan

**Last checked:** 2026-12-26. This replaces the status sections of [AUDIT_REPORT.md](AUDIT_REPORT.md) (2026-10-18).

**In short:** the analytics backend works. The dashboard works too. The AI features are not started. The project now runs on a local MariaDB database instead of Neon.

## 1. What is built

| Area | State | Where |
|---|---|---|
| Database schema | 13 tables, 3 migrations, models match the database | `backend/app/models/`, `backend/alembic/` |
| Products API | Create, list, get by ID or slug, delete | `backend/app/api/products.py` |
| CSV ingestion | Validation, duplicate detection, row-level errors, job history | `backend/app/ingestion/`, `backend/app/api/ingestion.py` |
| Analytics | DAU/WAU/MAU, activation, feature adoption, funnel, retention | `backend/app/analytics/metrics.py` |
| Analytics API | 6 endpoints under `/api/v1/products/{id}/analytics` | `backend/app/api/analytics.py` |
| Dashboard | Product picker, date range, metric cards, activity chart, funnel, adoption, retention, CSV import | `frontend/components/` |
| Tests | 43 tests. They need a migrated database, and roll back everything they write | `backend/tests/` |
| Demo data | `TaskFlow (demo)`: 400 invented users over 60 days | `scripts/generate_demo_data.py` |

### Checks run on 2026-12-26

The automated tests and schema check pass on the real local database. The other backend checks ran on a temporary MariaDB 13.1.2 server.

| Check | Result |
|---|---|
| Migrations up, down and up again | Pass, and the models match the database |
| Automated tests | 43 passed |
| Times on a server set to a non-UTC timezone | Saved and read correctly as UTC |
| Product create, CSV upload, duplicate rejection, cascade delete | Pass |
| Largest allowed CSV (100,000 rows) | Uploads in about 20 seconds |
| Frontend lint, type-check and `next build` | Pass |
| Dashboard in the browser | Checked on desktop and phone sizes, light and dark, with imports, bad files and the API switched off |

## 2. What is pending

| # | Item | Current state |
|---|---|---|
| 1 | Local database | **Done.** Running on MariaDB 13.1 with the demo data loaded |
| 2 | Commit the backend | **Done**, on branch `backend-mariadb`. Not pushed |
| 3 | Bug fixes | **Done**, apart from the items in section 3 |
| 4 | Dashboard | **Done.** Funnel and activation use fixed event names: `signup_completed`, `project_created`, `feature_used` |
| 5 | Demo data | **Done.** Loaded as `taskflow-demo` |
| 6 | Insights and recommendations | Tables exist; no code reads or writes them |
| 7 | LLM / agents / RAG | `agents/`, `llm/`, `rag/` are empty. Settings exist but nothing uses them |
| 8 | Web research | Settings only |
| 9 | Experiments, metrics history, subscriptions, sessions | Tables only |
| 10 | Login / access control | None. Anyone who can reach the API can delete a product |
| 11 | Root README and run instructions | **Done** |

## 3. Known defects

1. **No login.** Anyone who can reach the API can delete a product. Fine on this machine, not for a public deployment.
2. **Analytics still count in Python.** Each request reads all of a product's events. Move the counting into SQL before loading much more than the demo data.
3. **Two virtual environments.** Only `backend/.venv` is used; the one in the project root can be deleted.

## 4. Moving to local MariaDB

HeidiSQL is the client; MariaDB 13.1 is the server it connects to, on port 3306. The URL prefix stays `mysql+pymysql://` because MariaDB uses the MySQL driver.

### One server, one database per project

The MariaDB server is shared by several projects. Each project gets its own database and its own user, and that user can only reach that database. This project uses database `product_intelligence` and user `product_app`.

- Never put `root` in a project's `.env`.
- Never grant a project user access to `*.*`.
- Use a different password for each project.

### What changed in the code

- `JSONB` and `ARRAY` columns are now `JSON`; IDs are stored as 32-character text.
- Times are always saved and read as UTC (`backend/app/database/types.py`), whatever timezone the server uses.
- Text comparison is case-sensitive, as it was on Postgres, so event IDs `evt-A` and `evt-a` stay separate.
- The three migrations were edited in place, because they had never been committed. They now create a MariaDB database from empty.
- The driver is PyMySQL. `psycopg` was removed from `requirements.txt`, which is now plain UTF-8.
- The date filter now includes the whole end date.
- CSV rows are saved in bulk. One-by-one inserts were very slow.

**Do not run this code against the old Neon database**; its column types no longer match. On a new machine, follow the steps below before running the app.

### Steps

1. From the project root, run the setup script. It asks for the MariaDB root password, which it does not store:

   ```powershell
   backend\.venv\Scripts\python.exe scripts\setup_local_db.py
   ```

   It creates the `product_intelligence` database and the `product_app` user with a random password, updates `backend/.env`, creates the tables and loads the demo data. The old settings are kept in `backend/.env.before-mariadb`, which Git ignores. That file still holds the Neon password, so delete it once you no longer need it.

2. Load the larger demo product, from the project root:

   ```powershell
   backend\.venv\Scripts\python.exe scripts\generate_demo_data.py
   ```

3. Check it from `backend/`. All tests should pass:

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   .venv\Scripts\python.exe -m pytest -q
   ```

If the script says the user already exists and it belongs to this project, run it again with `--reset-password`.

## 5. Order of work

| Phase | Work | Done when |
|---|---|---|
| **1. Local database (done)** | Section 4 | All tests pass against local MariaDB |
| **2. Save and stabilise (done)** | Commit the backend, fix defects, make tests independent of existing data | Tests pass on an empty database |
| **3. Demo data (done)** | Script in `scripts/` generating about 60 days of events for a few hundred users | Every chart has meaningful data |
| **4. Dashboard (done)** | API client, product picker, metric cards, activity chart, funnel, retention table, feature list, CSV upload; loading, empty and error states | Upload a CSV in the browser and see the numbers change |
| **5. Rule-based insights** | Detect funnel drop-offs, low activation and falling retention; save to `insights` and `recommendations`; add endpoints and a dashboard panel | Each insight shows the numbers behind it |
| **6. AI layer** | One LLM client in `app/llm/`; explain insights and answer questions using the existing analytics functions as tools | Every number in an answer comes from a tool result, and the app still works with `LLM_ENABLED=false` |
| **7. Finish** | README, screenshots; login before any public deployment | A new developer can run it from the README |

Phases 1 to 4 give a complete demo. Phases 5 and 6 are what make it an "AI agent". Leave RAG, web research, experiments and subscriptions until after that.

### Decision needed before phase 6

The settings assume Ollama, which is not installed here. Choose between local Ollama (free, needs suitable hardware) and a hosted API (easier to run, paid per use).
