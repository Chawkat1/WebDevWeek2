from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Same GOOGLE_API_KEY rag_setup/phase7_evaluate/evaluate.py's DeepEval judge already reads
# from rag_setup/.env (gitignored, see rag_setup/.env.example) -- reused here rather than
# duplicating key management for the Gemini generation path.
_RAG_SETUP_ENV = Path(__file__).resolve().parent.parent.parent / "rag_setup" / ".env"


class Settings(BaseSettings):
    """Backend-only settings."""

    model_config = SettingsConfigDict(env_prefix="BACKEND_", env_file=_RAG_SETUP_ENV, extra="ignore")

    # https first: the Vite dev server now runs over https (see my-project/vite.config.ts) so its
    # scheme matches the .NET auth service's, which is what makes the SameSite=Lax refresh
    # cookie actually round-trip (schemeful same-site -- see that file's comment for the full
    # story). http is kept as a fallback only, not the expected path.
    cors_origins: list[str] = ["https://localhost:5173", "http://localhost:5173"]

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

    # Single Mongo instance shared with the .NET auth service -- FastAPI only ever touches its
    # own `chats` collection plus a strictly read-only view of `users` (see repositories/
    # users_readonly.py and the root README's ownership rule). Unprefixed: both services must
    # point at the same instance/db by construction, not by coincidence of matching prefixes.
    # Port 27018, not Mongo's default 27017 -- this machine has a pre-existing, unrelated native
    # mongod.exe Windows service already bound to 127.0.0.1:27017 (confirmed via `tasklist`/
    # `netstat`, 2026-07-23), which silently intercepts "localhost:27017" connections from
    # native Windows processes (like the .NET auth service) while WSL processes reach a
    # completely different target on the same nominal port (Docker Desktop's WSL2 port-forward
    # for a *container* bound to 27017) -- two different databases behind the identical-looking
    # URI depending which side of the WSL/Windows boundary you're on. Moving this project's own
    # Mongo container to the non-default 27018 sidesteps that collision entirely for both sides.
    mongo_uri: str = Field(default="mongodb://localhost:27018", validation_alias="MONGO_URI")
    mongo_db_name: str = Field(default="rag_app", validation_alias="MONGO_DB_NAME")

    # Shared HS256 signing secret -- .NET issues tokens with this key, FastAPI only ever verifies
    # (never issues). Unprefixed and must be byte-identical to .NET's `Jwt:SigningSecret` config
    # (see root README's "JWT verification" section) -- a backend-prefixed name here would wrongly
    # imply this is FastAPI's own secret to pick, when it's actually a cross-service contract.
    jwt_signing_secret: str = Field(
        default="dev-insecure-shared-secret-change-me-32bytes", validation_alias="JWT_SIGNING_SECRET"
    )
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = Field(default="rag-auth-service", validation_alias="JWT_ISSUER")


settings = Settings()
