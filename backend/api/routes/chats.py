from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.api.deps import get_db
from backend.repositories import chat_repository
from backend.schemas.chat import ChatCreate, ChatDetail, ChatSummary

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ChatSummary])
async def list_chats(db: Session = Depends(get_db)):
    return await run_in_threadpool(chat_repository.list_chats, db)


@router.post("", response_model=ChatSummary)
async def create_chat(payload: ChatCreate, db: Session = Depends(get_db)):
    return await run_in_threadpool(chat_repository.create_chat, db, payload.title)


@router.get("/{chat_id}", response_model=ChatDetail)
async def get_chat(chat_id: str, db: Session = Depends(get_db)):
    chat = await run_in_threadpool(chat_repository.get_chat, db, chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat


@router.delete("/{chat_id}", status_code=204)
async def delete_chat(chat_id: str, db: Session = Depends(get_db)):
    deleted = await run_in_threadpool(chat_repository.delete_chat, db, chat_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat not found")
