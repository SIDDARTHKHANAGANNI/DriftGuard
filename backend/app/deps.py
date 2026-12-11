from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.entities import MLModel, User
from app.security import decode_access_token
from app.services.api_keys import hash_api_key

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=\"Missing credentials\")
    user_id = decode_access_token(creds.credentials)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=\"Invalid token\")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=\"User not found\")
    return user


def get_model_by_api_key(
    x_api_key: Annotated[str | None, Header(alias=\"X-API-Key\")] = None,
    db: Session = Depends(get_db),
) -> MLModel:
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=\"Missing X-API-Key\")
    key_hash = hash_api_key(x_api_key)
    model = db.scalar(select(MLModel).where(MLModel.api_key_hash == key_hash))
    if not model:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=\"Invalid API key\")
    return model
