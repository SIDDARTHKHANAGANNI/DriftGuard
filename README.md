# DriftGuard

![Python](https://img.shields.io/badge/python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB)
![Docker](https://img.shields.io/badge/docker-compose-2496ED)

**Self-hosted ML observability platform.** Register models, log production predictions, detect data, prediction, and concept drift, track delayed-label performance, get alerts, and receive rule-based retrain recommendations. Runs fully locally. No paid APIs, no external keys.

## Why DriftGuard

Models degrade silently after deployment. DriftGuard catches four failure modes early:

| Failure mode | What changes | How DriftGuard detects it |
|---|---|---|
| Data drift | Input distributions | PSI, KS, Wasserstein, Jensen-Shannon, chi-square, domain-classifier AUC |
| Prediction drift | Model output distribution | Same tests on predictions and probabilities |
| Concept / label drift | Input-to-target relationship | Delayed-label performance tracking |
| Performance decay | Metrics drop once labels arrive | 9 classification and regression metrics |

## Highlights

- **10 drift checks** across numeric, categorical, prediction, and multivariate data
- **9 performance metrics** with delayed ground-truth joins
- **Root-cause view** ranking top drifting features (importance-weighted when baseline importance is provided)
- **Retrain recommendations**: `monitor` / `investigate` / `retrain`, with confidence and reasoning
- **Alerting**: in-app, email, and webhook channels with cooldown, dedupe, and auto-resolve
- **Python SDK** (`driftguard-sdk`) with batched, background-flushed logging
- **7 Dockerized services**, one-command demo
- **15 automated tests** (pytest)

## Results

Simulator validation across 3 demo models and 6 drift scenarios (sudden, gradual, covariate, label, concept, missing-value). Injected sudden drift detected with normalized scores of **0.87–0.97** on 400-event windows.

## Architecture

```mermaid
flowchart LR
    subgraph Producers
        APP[Your ML service / batch job]
        SDK[driftguard-sdk]
        SIM[Simulator]
    end

    subgraph DriftGuard
        API[FastAPI API]
        WORKER[Celery Worker]
        BEAT[Celery Beat]
        DB[(PostgreSQL)]
        REDIS[(Redis)]
        WEB[React Dashboard]
    end

    subgraph Dev Tools
        MAIL[MailHog SMTP]
    end

    APP --> SDK
    SIM --> SDK
    SDK -->|ingest predictions, labels,<br/>register baseline| API
    WEB -->|JWT auth + dashboard API| API
    API --> DB
    API --> REDIS
    BEAT -->|schedule checks| REDIS
    REDIS --> WORKER
    WORKER -->|drift reports, metrics,<br/>alerts, recommendations| DB
    API -->|alert dispatch| MAIL
```

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Database | PostgreSQL |
| Jobs | Celery, Redis, Celery Beat |
| Stats / ML | NumPy, pandas, SciPy, scikit-learn |
| Frontend | React, TypeScript, Vite, Tailwind, TanStack Query, Recharts |
| SDK | `driftguard-sdk` (in `/sdk`) |
| Infra | Docker Compose, MailHog |

## Quick start

Prerequisite: Docker Desktop or Docker Engine with Compose v2.

```bash
git clone https://github.com/SIDDARTHKHANAGANNI/driftguard.git
cd driftguard
cp .env.example .env
make demo
```

`make demo` starts the stack, seeds a demo user, creates demo models, streams drifted traffic, and runs a check.

Open http://localhost:3000 and log in:

- Email: `demo@driftguard.dev`
- Password: `demo12345`

| Service | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| API + docs | http://localhost:8000/docs |
| MailHog (alert emails) | http://localhost:8025 |
| PostgreSQL | localhost:5432 |
| Redis | localhost:6379 |

To run the stack without the demo: `docker compose up --build`.

### Run drift scenarios manually

```bash
docker compose exec -T api python -m simulator run --scenario sudden_drift --base-url http://localhost:8000
docker compose exec -T api python -m simulator run --scenario gradual_drift
docker compose exec -T api python -m simulator run --scenario missing_spike
docker compose exec -T api python -m simulator run --scenario concept_drift
```

## SDK usage

```bash
cd sdk
pip install -e .
```

```python
from driftguard_sdk import DriftGuardClient

client = DriftGuardClient(base_url="http://localhost:8000", api_key="dg_...")

# Upload baseline stats from training/reference data
client.register_model(
    X_train=X_train_df,
    y_pred_train=model.predict(X_train_df),
)

# Log production predictions (batched, background flush)
request_id = client.log(features={"age": 42, "country": "US"}, prediction=1, proba=0.91)

# Later, when ground truth arrives
client.log_label(request_id=request_id, label=1)

client.flush()
client.close()
```

Notes:

- `register_model(...)` uploads baseline stats to the model tied to the API key. Create the model in the UI or API first.
- `log(...)` is idempotent by `request_id` on the server.
- Works with any sklearn-style workflow. You pass features and predictions; the SDK does not wrap your model.

## Features

- Workspace and user auth (register, login, JWT)
- Per-model API keys for ingestion (generated locally, SHA-256 hashed in DB, shown once)
- Model registry: name, version, task type, feature schema, baseline stats, window and check settings
- Idempotent batch ingestion for predictions and labels
- Feature schema validation and basic rate limiting
- Scheduled checks via Celery Beat, plus manual "Run drift check"
- Dashboard: model health, drift timeline, feature drift table, prediction timeline, performance charts, alerts, recommendation, settings, onboarding snippet
- Simulator with 3 demo models and 6 drift scenarios

### Drift detectors

| Data type | Checks |
|---|---|
| Numeric | PSI, KS test, Wasserstein distance, Jensen-Shannon divergence |
| Categorical | Chi-square, PSI on frequencies, Jensen-Shannon divergence |
| Prediction / probability | Same tests as above |
| Data quality | Missing-rate, out-of-range |
| Multivariate | Domain classifier (logistic regression) AUC |

### Performance metrics

| Task | Metrics |
|---|---|
| Classification | AUC, F1, precision, recall, log loss, ECE |
| Regression | MAE, RMSE, WAPE |

All detectors return `statistic`, `p_value` (when applicable), a normalized `score` (0..1), `severity` (`none` / `warn` / `critical`), and `details`. Small samples return `insufficient_data` safely.

## Repository layout

```text
driftguard/
  backend/
    app/
      api/            # FastAPI routes (auth, models, ingestion, alerts, observability)
      detectors/      # numeric / categorical / multivariate drift detectors
      models/         # SQLAlchemy entities
      schemas/        # Pydantic schemas
      services/       # drift, perf, alerts, root-cause, recommendation logic
      workers/        # Celery app + scheduled tasks
      config.py db.py main.py security.py
    alembic/          # migrations
    tests/            # pytest suite
  sdk/                # driftguard-sdk Python package
  simulator/          # demo models + drift scenario runner
  frontend/           # React + Vite dashboard
  docker-compose.yml
  Makefile
  .env.example
```

## Local development (without Docker for app code)

```bash
# datastores
docker compose up -d db redis mailhog

# backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/mac: source .venv/bin/activate
pip install -e .[dev]
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload
```

```bash
# frontend (new terminal)
cd frontend
npm install
npm run dev
```

Run tests and lint:

```bash
cd backend
pytest
ruff check .
```

## Configuration

Copy `.env.example` to `.env`. Key settings:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | Postgres connection | `postgresql+psycopg://driftguard:driftguard@db:5432/driftguard` |
| `REDIS_URL` | Redis for Celery and rate limiting | `redis://redis:6379/0` |
| `JWT_SECRET` | JWT signing secret | `change-me` (**change in any non-local use**) |
| `CORS_ORIGINS` | Allowed frontend origins | `localhost:3000,5173` |
| `SMTP_*` | Alert email delivery | MailHog defaults |
| `DEFAULT_WINDOW_SIZE` | Default drift window size | `500` |
| `DEFAULT_CHECK_INTERVAL_MINUTES` | Default scheduled check interval | `5` |
| `DATA_RETENTION_DAYS` | Retention cleanup task | `90` |

## API overview

Interactive docs at `/docs`.

**Auth**

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`

**Models (JWT)**

- `POST /api/models` (returns API key once)
- `GET /api/models`
- `GET /api/models/{id}`
- `PATCH /api/models/{id}`
- `POST /api/models/{id}/baseline`
- `POST /api/models/{id}/check`
- `GET /api/models/{id}/drift-reports`
- `GET /api/models/{id}/metrics`
- `GET /api/models/{id}/recommendations`
- `GET /api/models/{id}/health`
- `GET /api/models/{id}/predictions/recent`

**Ingestion (model API key via `X-API-Key`)**

- `POST /api/ingest/predictions`
- `POST /api/ingest/labels`
- `POST /api/models/sdk/register-baseline`

**Alerts (JWT)**

- `GET` / `POST /api/alerts/models/{model_id}/rules`
- `DELETE /api/alerts/rules/{rule_id}`
- `GET /api/alerts/events`
- `POST /api/alerts/events/{event_id}/resolve`

## Detector details

### Numeric features

**PSI (Population Stability Index)**

$$PSI = \sum_i (p_i - q_i)\ln\frac{p_i}{q_i}$$

where $q$ is the baseline bin proportion and $p$ is the current proportion.
