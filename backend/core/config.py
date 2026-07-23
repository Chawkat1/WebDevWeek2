from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Same GOOGLE_API_KEY rag_setup/phase7_evaluate/evaluate.py's DeepEval judge already reads
# from rag_setup/.env (gitignored, see rag_setup/.env.example) -- reused here rather than
# duplicating key management for the Gemini generation path.
_RAG_SETUP_ENV = Path(__file__).resolve().parent.parent.parent / "rag_setup" / ".env"


class Settings(BaseSettings):
    """Backend-only settings. No DB/auth fields yet -- both are still
    undecided/deferred per plan.txt."""

    model_config = SettingsConfigDict(env_prefix="BACKEND_", env_file=_RAG_SETUP_ENV, extra="ignore")

    cors_origins: list[str] = ["http://localhost:5173"]

    # Defaults match weaviate.connect_to_local()'s own defaults.
    weaviate_host: str = "localhost"
    weaviate_port: int = 8080
    weaviate_grpc_port: int = 50051

    # Unprefixed (bypasses env_prefix above) -- matches the real env var name in rag_setup/.env.
    google_api_key: str | None = Field(default=None, validation_alias="GOOGLE_API_KEY")

    # Below this, retrieval is confident enough to answer strictly from RAG context (mode="rag").
    # Between MIN_SCORE (generate.py) and this, falls back to the model's own general knowledge
    # (mode="fallback") instead of forcing a strict-context answer onto an off-topic query.
    relevance_threshold: float = 0.75


settings = Settings()
