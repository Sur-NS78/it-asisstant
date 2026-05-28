"""
Authentication service: password hashing, user creation, login verification.
Uses passlib (bcrypt) for secure password storage.
"""
from __future__ import annotations

from typing import Optional

from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.models.db_models import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── Password helpers ───────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ── User CRUD ──────────────────────────────────────────────────────────────

def get_user_by_username(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: str) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()


def create_user(db: Session, username: str, password: str, email: str = "") -> User:
    """Create and persist a new user. Raises ValueError if username taken."""
    if get_user_by_username(db, username):
        raise ValueError(f"Username '{username}' is already taken.")
    user = User(
        username=username,
        email=email or None,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    """Return the User if credentials are valid, else None."""
    user = get_user_by_username(db, username)
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


def delete_user(db: Session, user_id: str) -> bool:
    """Delete a user and all their data (cascade). Returns True if found."""
    user = get_user_by_id(db, user_id)
    if not user:
        return False
    db.delete(user)
    db.commit()
    return True


def change_password(db: Session, user_id: str, new_password: str) -> bool:
    user = get_user_by_id(db, user_id)
    if not user:
        return False
    user.password_hash = hash_password(new_password)
    db.commit()
    return True
