import os
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Configure test env before importing app
os.environ[\"DATABASE_URL\"] = \"sqlite+pysqlite:///:memory:\"
os.environ[\"JWT_SECRET\"] = \"test-secret\"
os.environ[\"REDIS_URL\"] = \"redis://localhost:6379/0\"

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
import app.api.ingestion as ingestion_api  # noqa: E402
import app.deps as deps  # noqa: E402


def _noop_rate_limit(model_id: str) -> None:
    return None


ingestion_api._rate_limit = _noop_rate_limit


engine = create_engine(
    os.environ[\"DATABASE_URL\"],
    connect_args={\"check_same_thread\": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)
