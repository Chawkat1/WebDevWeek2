import weaviate
from fastapi import Request


def get_weaviate_client(request: Request) -> weaviate.WeaviateClient:
    return request.app.state.weaviate_client
