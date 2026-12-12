"""Authentication and user profile routes."""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.auth import TokenResponse, UserLogin, UserOut, UserRegister, UserUpdate
from backend.services.auth_service import authenticate_user, register_user, update_user_profile
from backend.utils.rate_limit import limiter
from backend.utils.security import get_client_ip, get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("15/minute")
def register(request: Request, payload: UserRegister, db: Session = Depends(get_db)):
    user, token = register_user(db, payload, ip_address=get_client_ip(request))
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("30/minute")
def login(request: Request, payload: UserLogin, db: Session = Depends(get_db)):
    user, token = authenticate_user(db, payload, ip_address=get_client_ip(request))
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserOut)
def update_me(
    request: Request,
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_user_profile(db, current_user, payload, ip_address=get_client_ip(request))
