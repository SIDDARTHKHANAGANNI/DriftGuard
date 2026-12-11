from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import alerts, auth, health, ingestion, models as models_api, observability
from app.config import settings
from app.logging_config import setup_logging

setup_logging()

app = FastAPI(title=settings.app_name, version=\"0.1.0\")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=[\"*\"],
    allow_headers=[\"*\"],
)

app.include_router(health.router)
app.include_router(auth.router, prefix=\"/api/auth\", tags=[\"auth\"])
app.include_router(models_api.router, prefix=\"/api/models\", tags=[\"models\"])
app.include_router(ingestion.router, prefix=\"/api/ingest\", tags=[\"ingestion\"])
app.include_router(alerts.router, prefix=\"/api/alerts\", tags=[\"alerts\"])
app.include_router(observability.router, prefix=\"/api\", tags=[\"observability\"])
