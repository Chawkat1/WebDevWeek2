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


def add_message(db: Session, chat_id: str, role: str, content: str, status: str = "complete") -> Message:
    message = Message(chat_id=chat_id, role=role, content=content, status=status)
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def get_message(db: Session, message_id: str) -> Message | None:
    return db.get(Message, message_id)


def finalize_message(db: Session, message_id: str, content: str, status: str = "complete") -> None:
    message = db.get(Message, message_id)
    if message is None:
        return
    message.content = content
    message.status = status
    db.commit()


def update_chat_title(db: Session, chat_id: str, title: str) -> None:
    chat = db.get(Chat, chat_id)
    if chat is None:
        return
    chat.title = title
    db.commit()


def reset_message_for_regeneration(db: Session, message_id: str) -> Message | None:
    message = db.get(Message, message_id)
    if message is None:
        return None
    message.content = ""
    message.status = "generating"
    db.commit()
    db.refresh(message)
    return message


def update_message_content(db: Session, message_id: str, content: str) -> Message | None:
    message = db.get(Message, message_id)
    if message is None:
        return None
    message.content = content
    db.commit()
    db.refresh(message)
    return message


def delete_messages_after(db: Session, chat_id: str, message_id: str) -> None:
    anchor = db.get(Message, message_id)
    if anchor is None:
        return
    stmt = select(Message).where(Message.chat_id == chat_id, Message.created_at > anchor.created_at)
    for message in db.execute(stmt).scalars():
        db.delete(message)
    db.commit()


def get_history_before(db: Session, chat_id: str, before: Message, limit: int = 12) -> list[Message]:
    """Prior turns strictly before `before` (the user message a generation is
    about to answer), oldest first, capped at `limit` to bound prompt growth
    on long chats -- threaded into the LLM's messages array so conversational
    follow-ups (e.g. "explain more") have real context to work from. Previously
    no history was threaded into any generation call at all."""
    stmt = (
        select(Message)
        .where(Message.chat_id == chat_id, Message.created_at < before.created_at)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    return list(reversed(list(db.execute(stmt).scalars())))


def get_preceding_user_message(db: Session, chat_id: str, assistant_message_id: str) -> Message | None:
    assistant_message = db.get(Message, assistant_message_id)
    if assistant_message is None:
        return None
    stmt = (
        select(Message)
        .where(
            Message.chat_id == chat_id,
            Message.role == "user",
            Message.created_at < assistant_message.created_at,
        )
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()
