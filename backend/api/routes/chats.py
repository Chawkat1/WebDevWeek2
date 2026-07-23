from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from backend.core.auth import get_current_user_id
from backend.repositories import chat_repository
from backend.schemas.chat import ChatCreate, ChatDetail, ChatSummary

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ChatSummary])
async def list_chats(user_id: str = Depends(get_current_user_id)):
    return await run_in_threadpool(chat_repository.list_chats, user_id)


@router.post("", response_model=ChatSummary)
async def create_chat(payload: ChatCreate, user_id: str = Depends(get_current_user_id)):
    return await run_in_threadpool(chat_repository.create_chat, user_id, payload.title)


@router.get("/{chat_id}", response_model=ChatDetail)
async def get_chat(chat_id: str, user_id: str = Depends(get_current_user_id)):
    chat = await run_in_threadpool(chat_repository.get_chat, chat_id, user_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat


@router.delete("/{chat_id}", status_code=204)
async def delete_chat(chat_id: str, user_id: str = Depends(get_current_user_id)):
    deleted = await run_in_threadpool(chat_repository.delete_chat, chat_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat not found")
