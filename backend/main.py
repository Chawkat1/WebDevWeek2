from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.chat import router as chat_router
from backend.api.routes.chats import router as chats_router
from backend.core.config import settings
from backend.repositories.db import init_db
from backend.repositories.weaviate_client import connect


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.weaviate_client = connect()
    try:
        yield
    finally:
        app.state.weaviate_client.close()


app = FastAPI(title="RAG Chat Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router, prefix="/api")
app.include_router(chats_router, prefix="/api")
