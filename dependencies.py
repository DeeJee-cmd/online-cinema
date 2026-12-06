from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from crud import get_user_by_email
from database import get_db
from models import User
from security import decode_token

ADMIN_ROLE = "admin"
MODERATOR_ROLE = "moderator"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


async def get_current_user(
        token: str = Depends(oauth2_scheme),
        db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_token(token)
    email = payload.get("sub") if payload else None
    if email is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await get_user_by_email(db, email)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    if not user.is_active:
        raise HTTPException(
            status_code=403, detail="User account is not activated."
        )
    return user


async def require_admin(
        current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != ADMIN_ROLE:
        raise HTTPException(
            status_code=403,
            detail="Access forbidden: admins only",
        )
    return current_user


async def require_moderator(
        current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role not in (MODERATOR_ROLE, ADMIN_ROLE):
        raise HTTPException(
            status_code=403,
            detail="Access forbidden: moderators only",
        )
    return current_user
