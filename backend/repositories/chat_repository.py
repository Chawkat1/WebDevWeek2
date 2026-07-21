from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.repositories.models import Chat, Message


def create_chat(db: Session, title: str | None = None) -> Chat:
    chat = Chat(title=title)
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat


def list_chats(db: Session) -> list[Chat]:
    stmt = select(Chat).order_by(Chat.created_at.desc())
    return list(db.execute(stmt).scalars())


def get_chat(db: Session, chat_id: str) -> Chat | None:
    stmt = select(Chat).options(selectinload(Chat.messages)).where(Chat.id == chat_id)
    return db.execute(stmt).scalar_one_or_none()


def delete_chat(db: Session, chat_id: str) -> bool:
    chat = db.get(Chat, chat_id)
    if chat is None:
        return False
    db.delete(chat)
    db.commit()
    return True


def add_message(db: Session, chat_id: str, role: str, content: str) -> Message:
    message = Message(chat_id=chat_id, role=role, content=content)
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
