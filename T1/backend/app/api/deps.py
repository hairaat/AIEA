from __future__ import annotations

import logging

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

logger = logging.getLogger(__name__)


def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not token:
        token = request.cookies.get("access_token")

    if not token:
        raise credentials_exception

    try:
        payload = decode_access_token(token)
    except ValueError as exc:
        logger.debug("JWT decode failed: %s", exc)
        raise credentials_exception from None

    user_id = payload.get("sub")
    if user_id is None:
        logger.debug("JWT payload missing 'sub' claim")
        raise credentials_exception

    try:
        user_id_int = int(user_id)
    except (TypeError, ValueError):
        logger.debug("JWT subject claim not an integer: %s", user_id)
        raise credentials_exception

    user = db.get(User, user_id_int)
    if not user:
        logger.debug("No user found for id %s", user_id_int)
        raise credentials_exception

    return user


def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user
