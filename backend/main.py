import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.chat import router as chat_router
from backend.api.routes.chats import router as chats_router
from backend.core.config import settings
from backend.rag.bridge import OLLAMA_HOST, OLLAMA_MODEL
from backend.repositories.db import init_db
from backend.repositories.weaviate_client import connect

# Without this, Python's root logger defaults to WARNING and silently drops every logger.info()
# call in the process -- including db.py's startup Mongo-connectivity log, whose entire purpose
# is to be loud and visible (see its docstring on why that matters for this project's real,
# confirmed local-dev Mongo port collision). uvicorn configures its OWN loggers regardless of
# this; this line is what makes ours (and any other plain `logging.getLogger(...)` in this
# codebase) actually reach the console too.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")


async def _warm_up_ollama() -> None:
    """Fire-and-forget: loads the model into GPU memory in the background at
    startup instead of paying that cost (measured ~215s cold, see bridge.py's
    keep_alive comment) on whichever user's message happens to arrive first."""
    try:
        async with httpx.AsyncClient(timeout=280) as http_client:
            await http_client.post(
                f"{OLLAMA_HOST}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": [{"role": "user", "content": "hi"}],
                    "stream": False,
                    "keep_alive": "30m",
                },
            )
    except Exception:
        pass  # best-effort -- the first real request will just pay the cold-start cost instead


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.weaviate_client = connect()
    asyncio.create_task(_warm_up_ollama())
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
