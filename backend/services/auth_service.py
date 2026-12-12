"""Authentication and user profile service."""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.models.user import User
from backend.schemas.auth import UserLogin, UserRegister, UserUpdate
from backend.services.audit_service import record_audit_log
from backend.utils.security import create_access_token, hash_password, verify_password


def register_user(db: Session, data: UserRegister, ip_address: Optional[str] = None) -> tuple[User, str]:
    """Create a new user account and return (user, jwt_token)."""
    existing = db.scalar(
        select(User).where(or_(User.email == data.email.lower(), User.username == data.username.lower()))
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists",
        )

    user = User(
        email=data.email.lower().strip(),
        username=data.username.lower().strip(),
        full_name=data.full_name.strip() if data.full_name else None,
        hashed_password=hash_password(data.password),
        preferences={"theme": "dark", "timezone": "UTC"},
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit_log(
        db,
        user_id=user.id,
        action="user.register",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    token = create_access_token(user_id=user.id, username=user.username)
    return user, token


def authenticate_user(db: Session, data: UserLogin, ip_address: Optional[str] = None) -> tuple[User, str]:
    """Verify credentials and return (user, jwt_token)."""
    ident = data.identifier.lower().strip()
    user = db.scalar(select(User).where(or_(User.email == ident, User.username == ident)))
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    record_audit_log(
        db,
        user_id=user.id,
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    token = create_access_token(user_id=user.id, username=user.username)
    return user, token


def update_user_profile(db: Session, user: User, data: UserUpdate, ip_address: Optional[str] = None) -> User:
    """Update authenticated user's profile and preferences."""
    if data.full_name is not None:
        user.full_name = data.full_name.strip()
    if data.preferences is not None:
        merged = dict(user.preferences or {})
        merged.update(data.preferences)
        user.preferences = merged

    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit_log(
        db,
        user_id=user.id,
        action="user.update_profile",
        resource_type="user",
        resource_id=user.id,
        ip_address=ip_address,
    )
    return user
