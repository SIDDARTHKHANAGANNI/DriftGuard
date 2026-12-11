from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.redis_client import get_redis

router = APIRouter(tags=[\"health\"])


@router.get(\"/healthz\")
def healthz(db: Session = Depends(get_db)) -> dict:
    db.execute(text(\"SELECT 1\"))
    r = get_redis()
    r.ping()
    return {\"status\": \"ok\"}
