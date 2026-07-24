import weaviate

from backend.core.config import settings


def connect() -> weaviate.WeaviateClient:
    """One client per process, connected on app startup and closed on
    shutdown by main.py's lifespan -- mirrors every rag_setup phase script's
    connect/close pattern, just once instead of per-request."""
    return weaviate.connect_to_local(
        host=settings.weaviate_host,
        port=settings.weaviate_port,
        grpc_port=settings.weaviate_grpc_port,
    )
