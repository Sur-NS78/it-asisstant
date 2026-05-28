"""
Conversation service: create/rename/delete chats, persist messages.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import Conversation, Message


# ── Conversations ──────────────────────────────────────────────────────────

def get_user_conversations(db: Session, user_id: str) -> List[Conversation]:
    """All conversations for a user, newest first."""
    return (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )


def get_conversation(db: Session, conv_id: str, user_id: str) -> Optional[Conversation]:
    """Fetch a single conversation, ensuring it belongs to the user."""
    return (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == user_id)
        .first()
    )


def create_conversation(db: Session, user_id: str, title: str = "New Chat") -> Conversation:
    conv = Conversation(user_id=user_id, title=title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def rename_conversation(db: Session, conv_id: str, user_id: str, new_title: str) -> bool:
    conv = get_conversation(db, conv_id, user_id)
    if not conv:
        return False
    conv.title = new_title.strip() or "Untitled"
    conv.updated_at = datetime.utcnow()
    db.commit()
    return True


def delete_conversation(db: Session, conv_id: str, user_id: str) -> bool:
    conv = get_conversation(db, conv_id, user_id)
    if not conv:
        return False
    db.delete(conv)
    db.commit()
    return True


# ── Messages ───────────────────────────────────────────────────────────────

def get_messages(db: Session, conv_id: str) -> List[Message]:
    return (
        db.query(Message)
        .filter(Message.conversation_id == conv_id)
        .order_by(Message.created_at)
        .all()
    )


def add_message(db: Session, conv_id: str, role: str, content: str) -> Message:
    """Append a message and bump the conversation's updated_at timestamp."""
    msg = Message(conversation_id=conv_id, role=role, content=content)
    db.add(msg)
    # bump conversation timestamp so sidebar sorts correctly
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if conv:
        conv.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(msg)
    return msg


def auto_title_from_first_message(db: Session, conv_id: str, user_id: str, text: str) -> None:
    """Set the conversation title from the first user message (truncated)."""
    conv = get_conversation(db, conv_id, user_id)
    if conv and conv.title in ("New Chat", ""):
        conv.title = text[:60] + ("…" if len(text) > 60 else "")
        db.commit()
