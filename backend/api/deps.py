from typing import Iterator

import weaviate
from fastapi import Request
from sqlalchemy.orm import Session

from backend.repositories.db import SessionLocal


def get_weaviate_client(request: Request) -> weaviate.WeaviateClient:
    return request.app.state.weaviate_client


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
