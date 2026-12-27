# Project Status and Completion Plan

**Last checked:** 2026-12-26. This replaces the status sections of [AUDIT_REPORT.md](AUDIT_REPORT.md) (2026-10-18).

**In short:** the analytics backend works. So do the dashboard, the rule-based insights and the AI question box, which uses a model running on this computer. The project now runs on a local MariaDB database instead of Neon.

## 1. What is built

| Area | State | Where |
|---|---|---|
| Database schema | 13 tables, 3 migrations, models match the database | `backend/app/models/`, `backend/alembic/` |
| Products API | Create, list, get by ID or slug, delete | `backend/app/api/products.py` |
| CSV ingestion | Validation, duplicate detection, row-level errors, job history | `backend/app/ingestion/`, `backend/app/api/ingestion.py` |
| Analytics | DAU/WAU/MAU, activation, feature adoption, funnel, retention | `backend/app/analytics/metrics.py` |
| Analytics API | 7 endpoints under `/api/v1/products/{id}/analytics` | `backend/app/api/analytics.py` |
| Insights | 5 checks that find problems and show the numbers behind them. See section 1.1 | `backend/app/analytics/insights.py` |
| Dashboard | Insights, question box, product picker, date range, metric cards, activity chart, funnel, adoption, retention, CSV import | `frontend/components/` |
| AI question box | Answers questions about a product from computed figures, using Ollama. See section 1.2 | `backend/app/services/assistant.py`, `backend/app/llm/` |
| Tests | 99 tests. They need a migrated database, and roll back everything they write | `backend/tests/` |
| Demo data | `TaskFlow (demo)`: 400 invented users over 60 days | `scripts/generate_demo_data.py` |

### Checks run on 2026-12-26

The automated tests and schema check pass on the real local database. The other backend checks ran on a temporary MariaDB 13.1.2 server.

| Check | Result |
|---|---|
| Migrations up, down and up again | Pass, and the models match the database |
| Automated tests | 99 passed on 2026-12-27. They use a stand-in for the AI model |
| Times on a server set to a non-UTC timezone | Saved and read correctly as UTC |
| Product create, CSV upload, duplicate rejection, cascade delete | Pass |
| Largest allowed CSV (100,000 rows) | Uploads in about 20 seconds |
| Frontend lint, type-check and `next build` | Pass |
| Dashboard in the browser | Checked on desktop and phone sizes, light and dark, with imports, bad files and the API switched off |

### 1.1 How insights work

`GET /api/v1/products/{id}/analytics/insights` runs these checks on all of a product's events:

| Check | Reports a problem when |
|---|---|
| Weekly active users | The latest 7 days have at least 20% fewer people than the 7 days before |
| Activation by platform | A platform activates at least 10 points fewer new users than the others |
| Funnel drop-off | At least 40% of new users are lost between two steps |
| Activation over time | Activation fell by at least 10 points between two-week periods |
| New-user retention over time | The share returning within 7 days fell by at least 10 points between two-week periods |

- **Enough data:** each group needs at least 30 people. A check that can't run says why.
- **Chance:** comparisons must also pass a significance test (p at or below 0.01). The funnel check has no comparison, so it uses only its limit.
- **Recent signups:** people whose first 7 days aren't complete are left out. This is why insight figures differ slightly from the metric cards.
- **Event names:** each product chooses which of its events mean signup, activation and feature use, in the "Event names" card on the Data page (`PUT /api/v1/products/{id}/event-names`). The defaults are `signup_completed`, `project_created` and `feature_used`. All checks except weekly users need the signup event, and some need the others.
- **Saving:** results are kept in `insights` and `recommendations`, and replaced after an import or a change of event names. After changing a rule, increase `RULES_VERSION`.

The limits are constants at the top of `backend/app/analytics/insights.py`. On generated data with an Android problem, the platform check found it in 105 of 107 datasets. With the problem removed, it raised a false alarm in 1 of 110.

### 1.2 How the AI question box works

`POST /api/v1/products/{id}/ask` takes a question and does this:

1. The model picks a topic from a fixed list. Questions about anything else are declined.
2. Code works out the period from the question ("week" is 7 days, "month" is 30, otherwise all data), computes the figures, and writes a one-line summary with the main conclusion.
3. That summary is the answer. The model adds a comment that fits the question, using only those figures. The dashboard shows both, with the figures underneath.
4. If the comment contains a number that isn't in the figures, it is left out.

The number check can't catch every mistake: the model could still attach a correct number to the wrong thing, or misjudge the question. That is why the calculated answer comes first.

**Setup:** install [Ollama](https://ollama.com/download), run `ollama pull llama3.2:3b`, set `LLM_ENABLED=true` in `backend/.env`, and restart the API. Everything else works without it.

**Tried on 2026-12-26 and 27** with 15 questions on the demo data, on a 2-core Ryzen 3 3200U without a usable graphics card. After fixes made along the way, each question got a correct calculated answer or was rightly declined. The questions were also used to find the problems, so expect some new wordings to be misunderstood. Answers took about 15 to 25 seconds, and about 40 when the model had to load first. Comments were mostly right but sometimes unhelpful.

### 1.3 Who can see and change what

- **Visitors:** no sign-in. They can see every product's metrics and insights and ask questions, but see no import history (file names, rejected rows) and can't change anything. This lets the dashboard be opened from a link on another site.
- **Owner:** signs in at `/#sign-in`, which nothing links to. Hiding it isn't the protection; the API is.

- **Accounts:** there is no public sign-up. Accounts are managed with `python -m app.accounts` in `backend/` (`add`, `password`, `remove`, `list`). Everyone with an account can change every product.
- **Protection:** every API route that changes something needs a session, except signing in and out and asking a question. A test fails if a new one is left open.
- **Visitor questions:** 10 per address every 15 minutes, and one at a time overall, because the AI model is slow.
- **Passwords:** at least 12 characters, stored as salted scrypt hashes.
- **Sessions:** last 14 days, in a cookie that page scripts can't read. The database stores only a hash of it. Changing a password signs the account out everywhere.
- **Guessing:** after 10 failed attempts for an email from one address, sign-in is blocked for up to 15 minutes. Counts are kept in memory, so they restart with the API and aren't shared between several API processes.
- **Other websites:** requests that change data are refused if they come from a site other than `FRONTEND_URL`.

**Before going online:**

- Use https for both the dashboard and the API, and set `FRONTEND_URL` to the dashboard's https address. This also restricts the cookie to https.
- Put both on the same site, such as `app.example.com` and `api.example.com`, or the browser won't send the cookie.
- Behind a proxy, run uvicorn with `--proxy-headers` and `--forwarded-allow-ips` set to the proxy, so the sign-in and question limits see real addresses.

There is no "forgot password" email; use the `password` command.

## 2. What is pending

| # | Item | Current state |
|---|---|---|
| 1 | Local database | **Done.** Running on MariaDB 13.1 with the demo data loaded |
| 2 | Commit the backend | **Done**, merged into `main` |
| 3 | Bug fixes | **Done**, apart from the items in section 3 |
| 4 | Dashboard | **Done**, with event names chosen per product |
| 5 | Demo data | **Done.** Loaded as `taskflow-demo` |
| 6 | Insights and recommendations | **Done**, with fixed rules and fixed advice |
| 7 | AI question box | **Done** with local Ollama. `agents/` and `rag/` are empty |
| 8 | Web research | Settings only |
| 9 | Experiments, metrics history, subscriptions, sessions | Tables only |
| 10 | Login / access control | **Done.** See section 1.3 |
| 11 | Root README and run instructions | **Done** |
| 12 | Automatic tests on GitHub | **Added** in `.github/workflows/tests.yml`: backend tests on MariaDB, migration check, frontend lint and build |

## 3. Known defects

1. **Analytics still count in Python.** Each request reads all of a product's events. Move the counting into SQL before loading much more than the demo data.
2. **Two virtual environments.** Only `backend/.venv` is used; the one in the project root can be deleted.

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
| **5. Rule-based insights (done)** | Detect funnel drop-offs, low activation and falling retention; save to `insights` and `recommendations`; add endpoints and a dashboard panel | Each insight shows the numbers behind it |
| **6. AI layer (done)** | One LLM client in `app/llm/`; explain insights and answer questions using the existing analytics functions as tools | Every number in an answer comes from a tool result, and the app still works with `LLM_ENABLED=false` |
| **7. Finish (done)** | README, screenshots and login | A new developer can run it from the README |

Phases 1 to 4 give a complete demo. Phases 5 and 6 are what make it an "AI agent". Leave RAG, web research, experiments and subscriptions until after that.

### AI service

Local Ollama was chosen: it is free, and data stays on this computer. A hosted service would give better answers; `backend/app/llm/ollama.py` is the only file that talks to the model.
