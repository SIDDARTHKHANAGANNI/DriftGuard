# DriftGuard

DriftGuard is a self-hosted ML model monitoring and drift detection platform. It lets teams register models, log production predictions/features, detect data/prediction/concept drift, track delayed ground-truth performance, receive alerts, and get rule-based retrain recommendations — fully locally with no external paid APIs.

## Problem statement

ML models degrade silently after deployment due to:
- **Data drift** (input distribution changes)
- **Prediction drift** (model outputs shift)
- **Concept/label drift** (relationship between inputs and target changes)
- **Performance decay** (metrics drop when labels arrive)

DriftGuard provides a local-first monitoring stack to detect these issues early and recommend action.

## Architecture

`mermaid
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
    SDK -->|/api/ingest/predictions\n/api/ingest/labels\n/api/models/sdk/register-baseline| API
    WEB -->|JWT auth + dashboard API| API
    API --> DB
    API --> REDIS
    BEAT -->|schedule checks| REDIS
    REDIS --> WORKER
    WORKER -->|drift reports, metrics, alerts, recommendations| DB
    API -->|alert dispatch| MAIL
`

## Stack

- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2
- **DB:** PostgreSQL
- **Jobs:** Celery + Redis (periodic drift checks via Celery Beat)
- **Stats/ML:** NumPy, pandas, SciPy, scikit-learn
- **Frontend:** React + TypeScript + Vite + Tailwind + TanStack Query + Recharts
- **SDK:** driftguard-sdk (pip-installable local package in /sdk)
- **Dev infra:** Docker Compose, MailHog (local SMTP sink)
- **CI:** GitHub Actions (ruff lint, pytest, frontend build)

No external paid APIs. No external API keys.

## Features (MVP implemented)

- Workspace + user auth (register/login, JWT)
- Per-model API keys for ingestion (generated locally, SHA-256 hashed in DB, shown once)
- Model registry (name, version, task type, feature schema, baseline stats, window/check settings)
- Batch ingestion endpoints for predictions and labels (idempotent by 
equest_id)
- Feature schema validation + basic rate limiting
- Drift detectors:
  - Numeric: PSI, KS test, Wasserstein distance, Jensen-Shannon divergence
  - Categorical: Chi-square, PSI on frequencies, Jensen-Shannon divergence
  - Prediction/probability drift (same tests)
  - Missing-rate and out-of-range checks
  - Multivariate drift: domain classifier (logistic regression) AUC
- Performance monitoring (delayed labels): AUC/F1/precision/recall/log loss/ECE for classification; MAE/RMSE/WAPE for regression
- Scheduled checks (Celery beat) + manual “Run drift check”
- Root cause view: top drifting features ranked by drift score (importance-weighted when baseline importance is provided)
- Rule-based retrain recommendation (monitor / investigate / retrain) with confidence and reasoning
- Alerts: rules CRUD, in-app + email (MailHog) + webhook channels, cooldown/dedupe, auto-resolve
- Dashboard: models health, drift timeline, feature drift table, prediction timeline, performance charts, alerts, recommendation, settings, onboarding snippet
- Simulator with 3 demo models and drift scenarios

## Repository layout

`	ext
driftguard/
  backend/
    app/
      api/            # FastAPI routes (auth, models, ingestion, alerts, observability)
      detectors/      # numeric/categorical/multivariate drift detectors
      models/         # SQLAlchemy entities
      schemas/        # Pydantic schemas
      services/       # drift/perf/alerts/root-cause/recommendation logic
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
`

## Setup (Docker, recommended)

### Prerequisites
- Docker Desktop / Docker Engine + Compose v2

### Run

`ash
cd driftguard
cp .env.example .env
# optional: edit JWT_SECRET / demo password
docker compose up --build
`

Services:
- Dashboard: http://localhost:3000
- API: http://localhost:8000 (docs: http://localhost:8000/docs)
- MailHog UI: http://localhost:8025
- Postgres: localhost:5432
- Redis: localhost:6379

## Quick demo (end-to-end)

This starts the stack, seeds a demo user, creates demo models, streams drifted traffic, and runs a check.

`ash
cd driftguard
cp .env.example .env
make demo
`

Then open http://localhost:3000 and log in with:
- **Email:** demo@driftguard.dev
- **Password:** demo12345

You should see demo models with drift reports/alerts after the simulator run.

Manual simulator examples:

`ash
# from host (if python env has deps) or inside api container
docker compose exec -T api python -m simulator run --scenario sudden_drift --base-url http://localhost:8000
docker compose exec -T api python -m simulator run --scenario gradual_drift
docker compose exec -T api python -m simulator run --scenario missing_spike
docker compose exec -T api python -m simulator run --scenario concept_drift
`

## Local development (without Docker for app)

`ash
# start datastores
docker compose up -d db redis mailhog

# backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/mac: source .venv/bin/activate
pip install -e .[dev]
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload
`

In another terminal:

`ash
cd frontend
npm install
npm run dev
`

## Environment variables

See .env.example. Key settings:

| Variable | Purpose | Default |
|---|---|---|
| DATABASE_URL | Postgres connection | postgresql+psycopg://driftguard:driftguard@db:5432/driftguard |
| REDIS_URL | Redis for Celery/rate limit | 
edis://redis:6379/0 |
| JWT_SECRET | JWT signing secret | change-me |
| CORS_ORIGINS | Allowed frontend origins | localhost:3000,5173 |
| SMTP_* | Alert email delivery | MailHog defaults |
| DEFAULT_WINDOW_SIZE | Default drift window size | 500 |
| DEFAULT_CHECK_INTERVAL_MINUTES | Default scheduled check interval | 5 |
| DATA_RETENTION_DAYS | Retention cleanup task | 90 |

## SDK usage

The SDK lives in /sdk (driftguard-sdk).

`ash
cd sdk
pip install -e .
`

`python
from driftguard_sdk import DriftGuardClient

client = DriftGuardClient(base_url="http://localhost:8000", api_key="dg_...")

# Compute and upload baseline stats from training/reference data
client.register_model(
    X_train=X_train_df,
    y_pred_train=model.predict(X_train_df),
)

# Log production predictions (batched + background flush)
request_id = client.log(features={"age": 42, "country": "US"}, prediction=1, proba=0.91)

# Later, when label arrives
client.log_label(request_id=request_id, label=1)

client.flush()
client.close()
`

Notes:
- 
egister_model(...) uploads baseline stats to the model associated with the API key (model creation is done in UI/API).
- log(...) is idempotent by 
equest_id on the server.
- The SDK supports any sklearn-style workflow (you pass features/predictions; it does not wrap the model).

## API overview

Auth:
- POST /api/auth/register
- POST /api/auth/login
- GET /api/auth/me

Models (JWT):
- POST /api/models (returns API key once)
- GET /api/models
- GET /api/models/{id}
- PATCH /api/models/{id}
- POST /api/models/{id}/baseline
- POST /api/models/{id}/check
- GET /api/models/{id}/drift-reports
- GET /api/models/{id}/metrics
- GET /api/models/{id}/recommendations
- GET /api/models/{id}/health
- GET /api/models/{id}/predictions/recent

Ingestion (model API key via X-API-Key):
- POST /api/ingest/predictions
- POST /api/ingest/labels
- POST /api/models/sdk/register-baseline

Alerts (JWT):
- GET/POST /api/alerts/models/{model_id}/rules
- DELETE /api/alerts/rules/{rule_id}
- GET /api/alerts/events
- POST /api/alerts/events/{event_id}/resolve

## Drift detectors and formulas

All detectors return: statistic, p_value (when applicable), normalized score (0..1), severity (
one|warn|critical), and details. Small samples return insufficient_data safely.

### Numeric features

- **PSI (Population Stability Index)**
  - \(PSI = \sum_i (p_i - q_i) \ln(p_i / q_i)\), where \(q\) is baseline bin proportion and \(p\) is current.
  - Thresholds (default): <0.1 none,  .1-0.2 warn, >=0.2 critical.
- **Kolmogorov-Smirnov (two-sample)**
  - Statistic \(D = \sup_x |F_b(x)-F_c(x)|\).
  - Severity uses p-value + effect size: p<0.05 & D>0.1 warn, p<0.01 & D>0.2 critical.
- **Wasserstein distance (Earth Mover's Distance)**
  - \(W_1(P,Q)\) computed via SciPy; normalized by baseline P95-P5 range for comparable scoring.
  - Normalized thresholds: >0.1 warn, >0.3 critical (default).
- **Jensen-Shannon divergence/distance**
  - \(JSD(P||Q)=\frac{1}{2}KL(P||M)+\frac{1}{2}KL(Q||M), M=\frac{1}{2}(P+Q)\); reported as \(\sqrt{JSD}\).
  - Thresholds: >0.1 warn, >0.2 critical.

### Categorical features

- **Chi-square test** on aligned frequency tables (baseline expected scaled to current total).
- **PSI on category frequencies** (same PSI formula on category proportions).
- **Jensen-Shannon distance** on category distributions.

### Missing/out-of-range

- **Missing-rate delta**: warn if absolute increase > 5%, critical > 20%.
- **Out-of-range rate** (numeric): fraction outside baseline min/max; warn >2%, critical >10%.

### Multivariate drift

- **Domain classifier**: train logistic regression to distinguish baseline vs current rows (label 0/1).
- Metric: ROC AUC. AUC ~0.5 means no separability (no drift); higher means drift.
- Score mapping: drift_score = max(0, (AUC-0.5)*2).
- Thresholds: AUC > 0.6 warn, > 0.7 critical.

### Performance monitoring

- Classification: AUC, F1, precision, recall, log loss, calibration ECE (10-bin).
- Regression: MAE, RMSE, WAPE.
- Decay score compares current window to baseline metrics (relative degradation).

## Evaluation / tests

### Automated tests

Run:

`ash
cd backend
pytest -q
cd ../sdk
pytest -q
`

Covered:
- Detector behavior on synthetic same-distribution vs drifted data
- Auth (register/login/me)
- Ingestion + schema validation + idempotency behavior
- End-to-end drift check from API
- Retrain recommendation rules
- SDK baseline/log/flush behavior (mocked transport)

### Evaluation harness (built-in smoke/eval tests)

The 	est_eval_smoke.py and detector tests act as a lightweight evaluation harness. They validate:
- **Detection on known drift:** mean shift and category shift are detected.
- **No false alarm on same distribution:** same-distribution samples remain 
one/low score.
- **Small-sample safety:** insufficient samples do not crash and return safe result.

Example local run output (captured from this build environment):

`	ext
Backend tests: 10 passed
SDK tests:    3 passed
`

| Scenario | Signal | Expected | Observed (tests) |
|---|---|---|---|
| Numeric same distribution (normal 0,1 vs 0,1) | PSI/KS/JS | no critical drift | pass |
| Numeric mean shift (0,1 -> 3,1) | PSI/KS/Wasserstein/JS | warn/critical | pass |
| Categorical same distribution | Chi-square/PSI/JS | none | pass |
| Categorical distribution shift | Chi-square/PSI/JS | warn/critical | pass |
| Small sample | all | safe no-crash | pass |
| Ingestion + drift check API | end-to-end | report generated | pass |

Limitations of eval: this is a synthetic smoke evaluation, not a benchmark on real production datasets. For production use, calibrate thresholds per model/domain.

## Design decisions & trade-offs

- **Local-first:** no paid APIs; SMTP uses local MailHog.
- **Batched ingestion + idempotency:** SDK batches logs; server dedupes by (model_id, request_id).
- **Rule-based root cause/retrain:** transparent and deterministic (no LLM dependency).
- **Pragmatic multivariate drift:** domain-classifier AUC is simple and effective; can be extended with SHAP on the domain classifier.
- **Reconstructed baseline samples:** baseline stats store hist/frequencies and a bounded sample for multivariate checks; exact raw baseline is not required.
- **Celery beat scheduler:** checks all models every minute and runs those due by per-model interval (simple and reliable for MVP).
- **SQLite-friendly tests / Postgres production:** tests use in-memory SQLite; production uses Postgres via Docker.

## Dashboard pages

- Login/Register
- Models list (health score badges)
- Model detail tabs: Overview, Feature Drift, Predictions, Performance, Alerts, Retrain, Settings
- Alert center
- Onboarding (SDK snippet)

## Demo GIF placeholder

_Add a GIF/screenshot here after running make demo_:

`	ext
docs/demo.gif (placeholder)
`

## Limitations

- No role-based access control beyond single-workspace owner.
- No streaming websocket updates (dashboard uses refresh/poll via queries/manual refresh).
- Domain-classifier multivariate drift uses a simple logistic model and sampled/reconstructed baseline.
- Thresholds are sensible defaults, not auto-tuned per dataset.
- Performance confidence intervals/bootstrap are available as utilities but not fully surfaced in UI.
- Retention cleanup deletes old rows but does not archive.

## Future work

- SHAP explanation shift for the monitored model (if model artifact is provided)
- Per-feature threshold configuration in UI
- Slack/Teams/webhook signing & richer alert routing
- Prometheus metrics + Grafana dashboards
- Segment/slice drift analysis
- Data export and audit trail
- S3/MinIO artifact storage for baselines and reports
- Authentication hardening (refresh tokens, SSO)

## Conventional commits

This repo was built in stepwise commits (chore: ..., eat: ..., 	est: ..., docs: ...).
